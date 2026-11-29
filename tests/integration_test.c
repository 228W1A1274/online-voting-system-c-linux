#define _POSIX_C_SOURCE 200809L
#include "voting_common.h"
#include <arpa/inet.h>
#include <errno.h>
#include <netdb.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#ifndef TEST_PORT
#define TEST_PORT "18080"
#endif
static const char *host = "127.0.0.1";
static const char *port = TEST_PORT;

static int connect_server(void) {
    struct addrinfo hints = {0}, *list = NULL;
    hints.ai_family = AF_UNSPEC; hints.ai_socktype = SOCK_STREAM;
    if (getaddrinfo(host, port, &hints, &list) != 0) return -1;
    int fd = -1;
    for (struct addrinfo *p = list; p; p = p->ai_next) {
        fd = socket(p->ai_family, p->ai_socktype, p->ai_protocol);
        if (fd >= 0 && connect(fd, p->ai_addr, p->ai_addrlen) == 0) break;
        if (fd >= 0) close(fd);
        fd = -1;
    }
    freeaddrinfo(list);
    return fd;
}

static int command(const char *text, char *response, size_t cap) {
    int fd = connect_server();
    if (fd < 0) return -1;
    size_t n = strlen(text);
    if (send(fd, text, n, 0) != (ssize_t)n || send(fd, "\n", 1, 0) != 1) { close(fd); return -1; }
    size_t used = 0;
    while (used + 1 < cap) {
        ssize_t r = recv(fd, response + used, cap - used - 1, 0);
        if (r <= 0) break;
        used += (size_t)r;
        if (memchr(response, '\n', used)) break;
    }
    response[used] = '\0';
    close(fd);
    return used ? 0 : -1;
}

static void check(const char *label, const char *cmd, const char *prefix) {
    char out[RESPONSE_SIZE];
    if (command(cmd, out, sizeof out) || strncmp(out, prefix, strlen(prefix))) {
        fprintf(stderr, "FAIL %s: command=%s response=%s\n", label, cmd, command(cmd, out, sizeof out) ? "<connection failed>" : out);
        exit(1);
    }
    printf("PASS %s\n", label);
}

#define WORKERS 24
static void *concurrent_voter(void *arg) {
    long id = (long)arg;
    char cmd[128], response[RESPONSE_SIZE];
    snprintf(cmd, sizeof cmd, "REGISTER ctest%ld 22 North", id);
    if (command(cmd, response, sizeof response) || strncmp(response, "OK", 2)) return (void *)1;
    if (command("VOTE C001", response, sizeof response) || strncmp(response, "OK", 2)) return (void *)1;
    return NULL;
}

int main(void) {
    if (getenv("VOTING_TEST_PORT")) port = getenv("VOTING_TEST_PORT");
    check("registration", "REGISTER ctest_adult 25 North", "OK");
    check("age restriction", "REGISTER ctest_minor 17 South", "OK");
    check("minor cannot vote", "VOTE C003", "ERROR");
    check("same-region vote accepted", "VOTE C001", "OK");
    check("duplicate vote prevented", "VOTE C002", "ERROR");
    check("candidate region restriction", "REGISTER ctest_region 30 North", "OK");
    check("cross-region vote prevented", "VOTE C003", "ERROR");
    pthread_t workers[WORKERS];
    for (long i = 0; i < WORKERS; ++i)
        if (pthread_create(&workers[i], NULL, concurrent_voter, (void *)(i + 1))) { perror("pthread_create"); return 1; }
    for (int i = 0; i < WORKERS; ++i) {
        void *result = NULL; pthread_join(workers[i], &result);
        if (result) { fprintf(stderr, "FAIL concurrent vote worker %d\n", i); return 1; }
    }
    puts("PASS concurrent voting");
    check("dashboard availability", "DASHBOARD", "RESULT");
    check("client-server connectivity after clients", "STATUS", "RESULT");
    puts("C integration tests passed");
    return 0;
}
