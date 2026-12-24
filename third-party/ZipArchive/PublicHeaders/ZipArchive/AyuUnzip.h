#ifndef AyuUnzip_h
#define AyuUnzip_h

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define AYU_UNZIP_DONE 0
#define AYU_UNZIP_NOT_ARCHIVE 1
#define AYU_UNZIP_PASSWORD 2
#define AYU_UNZIP_CORRUPT 3
#define AYU_UNZIP_NOT_WRITTEN 4
#define AYU_UNZIP_STOPPED 5

typedef struct AyuUnzipEntry {
    const char * _Nonnull name;
    uint64_t size;
    bool encrypted;
    bool link;
} AyuUnzipEntry;

typedef int32_t (*AyuUnzipVisitor)(void * _Nullable context, const AyuUnzipEntry * _Nonnull entry, char * _Nonnull target, int32_t capacity);

int32_t ayu_unzip(const char * _Nonnull archive, const char * _Nullable password, void * _Nullable context, AyuUnzipVisitor _Nonnull visitor);

#ifdef __cplusplus
}
#endif

#endif
