#include <string.h>
/* Copy src into dst (size n bytes), always NUL-terminating. */
void safe_copy(char *dst, const char *src, size_t n) {
    strncpy(dst, src, n);
    dst[n] = '\0';
}
