CC ?= gcc
CFLAGS ?= -std=c11 -Wall -Wextra -Wpedantic -O2 -pthread -Iinclude -include stdarg.h
LDLIBS ?= -pthread

.PHONY: all clean test run-server run-client

all: server client

server: src/server.c include/voting_common.h
	$(CC) $(CFLAGS) src/server.c $(LDLIBS) -o $@

client: src/client.c include/voting_common.h
	$(CC) $(CFLAGS) src/client.c $(LDLIBS) -o $@

integration-test: tests/integration_test.c include/voting_common.h
	$(CC) $(CFLAGS) tests/integration_test.c $(LDLIBS) -o $@

test: all integration-test
	sh ./scripts/test.sh

run-server: server
	./server 8080

run-client: client
	./client 127.0.0.1 8080

clean:
	rm -f server client integration-test
