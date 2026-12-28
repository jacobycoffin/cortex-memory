// Platform adapters for secure entropy, the reference KDF and atomic owner-only I/O.
#define _POSIX_C_SOURCE 200809L
#ifdef __APPLE__
#define _DARWIN_C_SOURCE 1
#endif
#include <stdint.h>
#include <stdio.h>
#include <errno.h>
#include <fcntl.h>
#include <string.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/stat.h>
#include <sys/file.h>
#ifdef __APPLE__
#include <CommonCrypto/CommonCryptoError.h>
#include <CommonCrypto/CommonKeyDerivation.h>
#else
#include <openssl/evp.h>
#include <openssl/rand.h>
#endif

int32_t cortex_entropy(unsigned char *out,size_t n) {
    if(n!=128) return 0;
#ifdef __APPLE__
    arc4random_buf(out,n); return 1;
#else
    return RAND_bytes(out,(int)n)==1;
#endif
}
int32_t cortex_derive(const unsigned char *password,size_t n,const unsigned char *salt,size_t sn,unsigned char *out,size_t size) {
    if(!n || n>1024 || sn!=16 || size!=32) return 0;
#ifdef __APPLE__
    return CCKeyDerivationPBKDF(kCCPBKDF2,(const char *)password,n,salt,sn,kCCPRFHmacAlgSHA256,310000,out,size)==kCCSuccess;
#else
    return PKCS5_PBKDF2_HMAC((const char *)password,n,salt,sn,310000,EVP_sha256(),size,out)==1;
#endif
}
static int load(const char *path,unsigned char *out,size_t cap) {
    struct stat st;
    int fd=open(path,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if(fd<0) return errno==ENOENT ? 0 : -1;
    int count=-1;
    if(!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_nlink==1 && st.st_uid==geteuid() &&
       !(st.st_mode&077) && st.st_size>0 && (size_t)st.st_size<cap && read(fd,out,cap)==st.st_size && !memchr(out,0,st.st_size)) count=st.st_size;
    close(fd); return count;
}
int32_t cortex_private_read(const unsigned char *path,size_t len,unsigned char *out,size_t cap) {
    if(!len || path[len-1] || memchr(path,0,len-1)) return -1;
    return load((const char *)path,out,cap);
}
int32_t cortex_auth_swap(const unsigned char *path,size_t len,const unsigned char *old,size_t n,const unsigned char *data,size_t count) {
    if(len<3 || len>4000 || path[len-1] || memchr(path,0,len-1) || !count || count>=4096) return 0;
    char parent[4096],tmp[4096]; unsigned char buf[4096]; struct stat st;
    memcpy(parent,path,len); char *base=strrchr(parent,'/'); if(!base || base==parent) return 0;
    *base=0;
    int dir=open(parent,O_RDONLY|O_NOFOLLOW|O_DIRECTORY|O_CLOEXEC);
    if(dir<0) return 0;
    int ok=0;
    if(fstat(dir,&st) || st.st_uid!=geteuid() || (st.st_mode&0022) || flock(dir,LOCK_EX|LOCK_NB)) goto done;
    int existing=load((const char *)path,buf,sizeof buf);
    if(existing<0 || n!=(size_t)existing || (n && memcmp(buf,old,n))) goto done;
    snprintf(tmp,sizeof tmp,"%s.XXXXXX",(const char *)path);
    int fd=mkstemp(tmp); if(fd<0) goto done;
    int ready= !fchmod(fd,0600) && write(fd,data,count)==(ssize_t)count && fsync(fd)==0;
    if(close(fd) || !ready || rename(tmp,(const char *)path)) { unlink(tmp); goto done; }
    ok=fsync(dir)==0;
done:
    close(dir);return ok;
}

#ifdef __APPLE__
#include <CommonCrypto/CommonHMAC.h>
#else
#include <openssl/hmac.h>
#endif
int32_t cortex_session_mac(const unsigned char *key,size_t k,const unsigned char *data,size_t n,unsigned char *out,size_t size) {
    if(k!=32 || !n || size!=32) return 0;
#ifdef __APPLE__
    CCHmac(kCCHmacAlgSHA256,key,k,data,n,out);
    return 1;
#else
    unsigned int len=0;
    return HMAC(EVP_sha256(),key,32,data,n,out,&len)!=NULL && len==32;
#endif
}
int32_t cortex_fixed_equal(const unsigned char *a,size_t n,const unsigned char *b,size_t m) {
    if(!n || n!=m) return 0;
    volatile unsigned char diff=0;
    for(size_t i=0;i<n;i++) diff|=a[i]^b[i];
    return diff==0;
}
#include <time.h>
uint64_t cortex_session_now(void) { return (uint64_t)time(NULL); }
