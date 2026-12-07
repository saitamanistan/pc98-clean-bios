CC := cc
CFLAGS := -O2 -fPIC -Wall -Wextra
UC_INC := $(shell ../../.venv/bin/python -c "import unicorn, os; print(os.path.join(os.path.dirname(unicorn.__file__), 'include'))")

all: libunicorn_genuine.so

libunicorn_genuine.so: unicorn_genuine_c.c
	$(CC) $(CFLAGS) -I$(UC_INC) -shared -o $@ $<

clean:
	rm -f libunicorn_genuine.so
