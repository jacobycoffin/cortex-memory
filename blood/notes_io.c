// Bounded traversal below one explicitly supplied directory. Never follow links.
#define _POSIX_C_SOURCE 200809L
#ifdef __APPLE__
#define _DARWIN_C_SOURCE 1
#endif
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include <strings.h>
// Each frame owns fd. Relative names are assembled only for output.
// All traversal is descriptor-relative to the verified parent.
static int32_t scan_notes(int fd, const char *prefix, unsigned depth, unsigned *budget,
                          unsigned char *out, size_t cap) {
    struct stat st;
    size_t used = 0;
    int32_t result = -1;
    DIR *dir = fdopendir(fd);
    if (!dir) { close(fd); return -1; }
    if (fstat(fd,&st) || st.st_uid!=geteuid() || (st.st_mode & 0022)) goto done;
    for (;;) {
        errno=0;
        struct dirent *entry=readdir(dir);
        if (!entry) { if (!errno) result=(int32_t)used; break; }
        const char *name=entry->d_name;
        if (!strcmp(name,".") || !strcmp(name,"..")) continue;
        if (!*budget) goto done;
        --*budget;
        size_t base=strlen(prefix), len=strlen(name), n=base+len;
        if (fstatat(fd,name,&st,AT_SYMLINK_NOFOLLOW)) goto done;
        if (S_ISDIR(st.st_mode)) {
            if (name[0]=='.' || !strcmp(name,"node_modules") || !strcmp(name,"attachments") || !strcmp(name,"assets")) continue;
            if (depth>=12 || n>=128) goto done;
            int sub=openat(fd,name,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
            if (sub<0) goto done;
            struct stat child;
            if (fstat(sub,&child) || child.st_dev!=st.st_dev || child.st_ino!=st.st_ino) {
                close(sub); goto done;
            }
            char path[130];
            memcpy(path,prefix,base);
            memcpy(path+base,name,len);
            path[n]='/'; path[n+1]=0;
            int32_t added=scan_notes(sub,path,depth+1,budget,out+used,cap-used);
            if (added<0) goto done;
            used+=(size_t)added;
            continue;
        }
        if (!S_ISREG(st.st_mode)) goto done;
        if (len<4 || strcmp(name+len-3,".md")) continue;
        if (!strcasecmp(prefix,"_meta/") && !strcasecmp(name,"build info.md")) continue;
        if (name[0]=='.' || n>128 || st.st_uid!=geteuid() || st.st_nlink!=1 || (st.st_mode & 0022) ||
            st.st_size<=0 || st.st_size>65536 || used+n+2+st.st_size>cap) goto done;
        int file=openat(fd,name,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
        if (file<0) goto done;
        struct stat opened;
        if (fstat(file,&opened) || opened.st_dev!=st.st_dev || opened.st_ino!=st.st_ino ||
            opened.st_uid!=geteuid() || opened.st_size!=st.st_size || opened.st_nlink!=1 || opened.st_mode!=st.st_mode) {
            close(file); goto done;
        }
        memcpy(out+used,prefix,base); memcpy(out+used+base,name,len+1); used+=n+1;
        ssize_t count=read(file,out+used,(size_t)st.st_size+1);
        close(file);
        if (count!=st.st_size || memchr(out+used,0,count)) goto done;
        used+=count; out[used++]=0;
    }
done:
    closedir(dir);
    return result;
}
static int snapshot_root(const unsigned char *root,size_t len);
// Return NUL-separated name/body pairs. Fail the entire scan on partial reads.
int32_t cortex_notes(const unsigned char *root, size_t len, unsigned char *out, size_t cap) {
    if (!len || root[len-1] || root[0]!='/' || memchr(root,0,len-1)) return -1;
    int fd = snapshot_root(root,len);
    if (fd < 0) return -1;
    unsigned budget=8192;
    return scan_notes(fd,"",0,&budget,out,cap);
}
#include <stdlib.h>
extern int32_t cortex_digest(const unsigned char *,size_t,unsigned char *,size_t);
struct module_entry { char name[256]; unsigned char digest[32]; };
static int module_order(const void *a,const void *b) {
    return strcmp(((const struct module_entry *)a)->name,((const struct module_entry *)b)->name);
}
// Explicit offline snapshots only. Never return module contents to the caller.
static int snapshot_root(const unsigned char *root,size_t len) {
    if (!len || root[len-1] || root[0]!='/' || memchr(root,0,len-1)) return -1;
    int flags=O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC;
    int fd=open("/",flags);
    if (fd<0) return -1;
    char *path=strdup((const char *)root), *ctx=NULL;
    if (!path) { close(fd); return -1; }
    for (char *part=strtok_r(path,"/",&ctx);part;part=strtok_r(NULL,"/",&ctx)) {
        struct stat component;
        if (!strcmp(part,"..")) { free(path); close(fd); return -1; }
        if (fstatat(fd,part,&component,AT_SYMLINK_NOFOLLOW)) {
            int missing=errno==ENOENT;
            free(path); close(fd); return missing ? -2 : -1;
        }
        if (!S_ISDIR(component.st_mode)) {
            free(path); close(fd); return S_ISLNK(component.st_mode) ? -1 : -2;
        }
        int next=openat(fd,part,flags);
        close(fd);
        if (next<0) { free(path); return -1; }
        fd=next;
    }
    free(path);
    return fd;
}
int32_t cortex_modules(const unsigned char *root,size_t len,unsigned char *out,size_t cap) {
    int fd=snapshot_root(root,len);
    if (fd<0) return fd;
    DIR *dir=fdopendir(fd);
    if (!dir) { close(fd); return -1; }
    struct module_entry *entries=calloc(1024,sizeof(*entries));
    unsigned char *buf=malloc(1048577);
    struct stat st;
    int32_t result=-1;
    size_t count=0,used=0;
    if (!entries || !buf || fstat(fd,&st) || st.st_uid!=geteuid() || (st.st_mode&0022)) goto finish;
    for (;;) {
        errno=0;
        struct dirent *e=readdir(dir);
        if (!e) { if (errno) goto finish; break; }
        const char *name=e->d_name;
        size_t n=strlen(name);
        if (n<4 || strcmp(name+n-3,".py")) continue;
        if (fstatat(fd,name,&st,AT_SYMLINK_NOFOLLOW)) goto finish;
        if (S_ISDIR(st.st_mode)) continue;
        if (count>=1024 || n>=256 || !S_ISREG(st.st_mode) || st.st_uid!=geteuid() ||
            st.st_nlink!=1 || (st.st_mode&0022) || st.st_size<0 || st.st_size>1048576) goto finish;
        int file=openat(fd,name,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
        if (file<0) goto finish;
        struct stat opened;
        int ok=!fstat(file,&opened) && opened.st_dev==st.st_dev && opened.st_ino==st.st_ino &&
            opened.st_mode==st.st_mode && opened.st_uid==st.st_uid && opened.st_nlink==1 &&
            read(file,buf,(size_t)st.st_size+1)==st.st_size;
        close(file);
        if (!ok || !cortex_digest(buf,st.st_size,entries[count].digest,32)) goto finish;
        memcpy(entries[count++].name,name,n+1);
    }
    qsort(entries,count,sizeof(*entries),module_order);
    const char hex[]="0123456789abcdef";
    for (size_t i=0;i<count;i++) {
        size_t n=strlen(entries[i].name)+1;
        if (used+n+17>cap) goto finish;
        memcpy(out+used,entries[i].name,n); used+=n;
        for (size_t j=0;j<8;j++) {
            unsigned char v=entries[i].digest[j];
            out[used++]=hex[v>>4]; out[used++]=hex[v&15];
        }
        out[used++]=0;
    }
    result=(int32_t)used;
finish:
    free(buf); free(entries); closedir(dir); return result;
}
// Explicit, non-Git source snapshots. Source is consumed internally, never printed.
#include <stdio.h>
static int scan_source(int fd,const char *prefix,unsigned depth,unsigned *budget,
                       unsigned char *out,size_t cap,size_t *used) {
    DIR *dir=fdopendir(fd);
    if (!dir) { close(fd); return -1; }
    struct stat st;
    int rc=-1;
    if (depth>16 || fstat(fd,&st) || st.st_uid!=geteuid() || (st.st_mode&0022)) goto done;
    for (;;) {
        errno=0;
        struct dirent *entry=readdir(dir);
        if (!entry) { if (!errno) rc=0; break; }
        const char *name=entry->d_name;
        if (!strcmp(name,".") || !strcmp(name,"..") || !strcmp(name,"tests") ||
            !strcmp(name,"vendor") || !strcmp(name,"node_modules") || !strcmp(name,"__pycache__")) continue;
        if (!*budget || !strcmp(name,".git") || fstatat(fd,name,&st,AT_SYMLINK_NOFOLLOW) || S_ISLNK(st.st_mode)) break;
        --*budget;
        char path[1024];
        int n=snprintf(path,sizeof(path),"%s%s",prefix,name);
        if (n<=0 || (size_t)n+2>sizeof(path)) break;
        if (S_ISDIR(st.st_mode)) {
            path[n]='/'; path[n+1]=0;
            int sub=openat(fd,name,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
            if (sub<0 || scan_source(sub,path,depth+1,budget,out,cap,used)) break;
            continue;
        }
        if (n<3 || strcmp(path+n-3,".py")) continue;
        if (!S_ISREG(st.st_mode) || st.st_uid!=geteuid() || st.st_nlink!=1 || (st.st_mode&0022)
            || st.st_size<0 || st.st_size>1048576 || *used+n+2+st.st_size>cap) break;
        int file=openat(fd,name,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
        if (file<0) break;
        struct stat opened;
        unsigned char *body=out+*used+n+1;
        int ok=!fstat(file,&opened) && opened.st_dev==st.st_dev && opened.st_ino==st.st_ino &&
            opened.st_mode==st.st_mode && opened.st_uid==st.st_uid && opened.st_nlink==1 &&
            opened.st_size==st.st_size && read(file,body,st.st_size+1)==st.st_size;
        close(file);
        if (!ok || memchr(body,0,st.st_size)) break;
        memcpy(out+*used,path,n+1); body[st.st_size]=0; *used+=n+2+st.st_size;
    }
done:
    closedir(dir); return rc;
}
int32_t cortex_sources(const unsigned char *root,size_t len,unsigned char *out,size_t cap) {
    int fd=snapshot_root(root,len);
    if (fd<0) return fd;
    size_t used=0;
    unsigned budget=4096;
    return scan_source(fd,"",0,&budget,out,cap,&used) ? -1 : (int32_t)used;
}
