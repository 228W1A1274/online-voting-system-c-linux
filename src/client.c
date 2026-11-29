#define _POSIX_C_SOURCE 200809L
#include "voting_common.h"
#include <netdb.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

int main(int argc,char **argv){
    if(argc!=3){fprintf(stderr,"Usage: %s <host> <port>\n",argv[0]);return 2;}
    struct addrinfo hints={0},*res=NULL;hints.ai_family=AF_UNSPEC;hints.ai_socktype=SOCK_STREAM;
    int rc=getaddrinfo(argv[1],argv[2],&hints,&res);if(rc){fprintf(stderr,"getaddrinfo: %s\n",gai_strerror(rc));return 1;}
    int fd=-1;for(struct addrinfo *p=res;p;p=p->ai_next){fd=socket(p->ai_family,p->ai_socktype,p->ai_protocol);if(fd>=0&&connect(fd,p->ai_addr,p->ai_addrlen)==0)break;if(fd>=0)close(fd);fd=-1;}freeaddrinfo(res);
    if(fd<0){perror("connect");return 1;}fprintf(stderr,"Connected. Commands: REGISTER, AUTH, CANDIDATES, VOTE, STATUS, STATS, DASHBOARD, REPORT, QUIT\n");
    char line[BUFFER_SIZE];while(fgets(line,sizeof line,stdin)){size_t n=strlen(line);if(n==0)continue;if(line[n-1]!='\n'){fprintf(stderr,"Command too long\n");break;}if(send(fd,line,n,0)<0){perror("send");break;}
        char response[RESPONSE_SIZE];size_t used=0;while(used+1<sizeof response){ssize_t r=recv(fd,response+used,sizeof response-used-1,0);if(r<=0){used=0;break;}used+=(size_t)r;response[used]='\0';if(memchr(response,'\n',used))break;}
        if(!used){fprintf(stderr,"Server disconnected\n");break;}fputs(response,stdout);if(!strncmp(line,"QUIT",4))break;
    }close(fd);return 0;
}
