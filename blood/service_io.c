// Platform calls only. HTTP parsing, routing and trust policy live in Blood.
#define _POSIX_C_SOURCE 200809L
#ifdef __APPLE__
#define _DARWIN_C_SOURCE 1
#include <CommonCrypto/CommonHMAC.h>
#else
#include <openssl/hmac.h>
#endif
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdint.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

int32_t cortex_service_mac(const unsigned char *key,size_t n,const unsigned char *msg,size_t m,
                           unsigned char *out,size_t cap) {
    if (cap!=32 || n!=32) return 0;
#ifdef __APPLE__
    CCHmac(kCCHmacAlgSHA256,key,n,msg,m,out);
    return 1;
#else
    return HMAC(EVP_sha256(),key,n,msg,m,out,NULL)!=NULL;
#endif
}
int32_t cortex_service_equal(const unsigned char *a,size_t n,const unsigned char *b,size_t m) {
    if (n!=m || !n) return 0;
    volatile unsigned char diff=0;
    for (size_t i=0;i<n;i++) diff |= a[i]^b[i];
    return diff==0;
}

static int64_t millis(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC,&ts);
    return ts.tv_sec*1000LL+ts.tv_nsec/1000000;
}
static int ready(int fd,short events,int64_t deadline) {
    struct pollfd p={.fd=fd,.events=events};
    for (;;) {
        int64_t left=deadline-millis();
        if (left<=0) return 0;
        int rc=poll(&p,1,(int)left);
        if (rc<0 && errno==EINTR) continue;
        return rc>0;
    }
}
// Only a literal loopback socket. No DNS, environment proxies or redirects.
int32_t cortex_service_exchange(uint64_t port,const unsigned char *data,size_t len,
                                unsigned char *out,size_t cap) {
    if (!port || port>65535) return -1;
    int fd=socket(AF_INET,SOCK_STREAM,0);
    if (fd<0) return -1;
    int result=-1, flags=0;
    int64_t deadline=millis()+5000;
#ifdef SO_NOSIGPIPE
    int yes=1;
    if (setsockopt(fd,SOL_SOCKET,SO_NOSIGPIPE,&yes,sizeof yes)) goto done;
#else
    flags=MSG_NOSIGNAL;
#endif
    struct sockaddr_in addr={.sin_family=AF_INET,.sin_port=htons(port),
                             .sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
    if (fcntl(fd,F_SETFL,O_NONBLOCK)<0) goto done;
    if (connect(fd,(struct sockaddr *)&addr,sizeof addr)<0 && errno!=EINPROGRESS) goto done;
    while (len) {
        if (!ready(fd,POLLOUT,deadline)) goto done;
        ssize_t n=send(fd,data,len,flags);
        if (n<0 && (errno==EINTR || errno==EAGAIN)) continue;
        if (n<=0) goto done;
        data+=n;
        len-=n;
    }
    size_t used=0;
    while (used<cap && ready(fd,POLLIN,deadline)) {
        ssize_t n=recv(fd,out+used,cap-used,0);
        if (n<0 && (errno==EINTR || errno==EAGAIN)) continue;
        if (n<0) break;
        if (!n) { result=(int32_t)used; break; }
        used+=n;
    }
done:
    close(fd);
    return result;
}

// Walk individual components beneath a trusted directory without following links.
int64_t cortex_service_asset(const unsigned char *root,size_t r,const unsigned char *name,size_t n,
                             unsigned char *out,size_t cap) {
    if (!r || root[r-1] || memchr(root,0,r-1) || !n || n>1024 || memchr(name,0,n)) return -1;
    int fd=open((const char*)root,O_DIRECTORY|O_RDONLY|O_NOFOLLOW);
    if (fd<0) return -1;
    int64_t result=-1;
    char path[1025];
    memcpy(path,name,n);
    path[n]=0;
    char *part=path,*slash;
    do {
        slash=strchr(part,'/');
        if (slash) *slash=0;
        if (!*part || !strcmp(part,".") || !strcmp(part,"..")) goto done;
        int next=openat(fd,part,O_NOFOLLOW|O_RDONLY|O_NONBLOCK|(slash?O_DIRECTORY:0));
        close(fd);
        if (next<0) return -1;
        fd=next;
        if (slash) part=slash+1;
    } while (slash);
    struct stat st;
    if (fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_size<0 || st.st_size>8388608) goto done;
    if (!cap) { result=st.st_size; goto done; }
    if (st.st_size+8!=(int64_t)cap) goto done;
#ifdef __APPLE__
    struct timespec stamp=st.st_mtimespec;
#else
    struct timespec stamp=st.st_mtim;
#endif
    uint64_t ns=(uint64_t)stamp.tv_sec*1000000000+stamp.tv_nsec;
    for (int i=0;i<8;i++) out[i]=(unsigned char)(ns>>(56-i*8));
    size_t pos=8;
    while (pos<cap) {
        ssize_t got=read(fd,out+pos,cap-pos);
        if (got<=0) goto done;
        pos+=got;
    }
    result=st.st_size;
done:
    close(fd);
    return result;
}
