/* Enough ISO C declarations for the freestanding PM runtime. */
#ifndef PROC_MUSIC_WEB_STRING_H
#define PROC_MUSIC_WEB_STRING_H
#include <stddef.h>
void *memset(void *, int, size_t);
void *memcpy(void *, const void *, size_t);
int memcmp(const void *, const void *, size_t);
int strcmp(const char *, const char *);
#endif
