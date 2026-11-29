CC=gcc
CFLAGS=-std=c11 -Wall -Wextra -O2 -pthread -Iinclude
LDLIBS=-pthread

all: server client

server: src/server.c
	$(CC) $(CFLAGS) src/server.c $(LDLIBS) -o server

client: src/client.c
	$(CC) $(CFLAGS) src/client.c $(LDLIBS) -o client

clean:
	rm -f server client data/audit.log

run-server:
	./server 8080

run-client:
	./client 127.0.0.1 8080

.PHONY: all clean run-server run-client
