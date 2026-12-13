CC := cc
CFLAGS := -O2 -fPIC -Wall -Wextra
UC_INC := $(shell ../../.venv/bin/python -c "import unicorn, os; print(os.path.join(os.path.dirname(unicorn.__file__), 'include'))")

all: libunicorn_pc98.so

libunicorn_pc98.so: unicorn_pc98_c.c ../core/pc98_gfx.c ../core/pc98_gfx.h
	$(CC) $(CFLAGS) -I$(UC_INC) -I../core -shared -o $@ unicorn_pc98_c.c ../core/pc98_gfx.c

clean:
	rm -f libunicorn_pc98.so
