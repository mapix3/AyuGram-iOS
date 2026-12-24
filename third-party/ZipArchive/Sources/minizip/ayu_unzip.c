#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "mz.h"
#include "mz_compat.h"
#include <ZipArchive/AyuUnzip.h>

#define AYU_UNZIP_BUFFER 65536

static bool ayu_unzip_write(int file, const uint8_t *data, size_t size) {
    while (size > 0) {
        ssize_t written = write(file, data, size);
        if (written < 0 && errno == EINTR) {
            continue;
        }
        if (written <= 0) {
            return false;
        }
        data += written;
        size -= (size_t)written;
    }
    return true;
}

static int32_t ayu_unzip_entry(unzFile zip, const AyuUnzipEntry *entry, const char *password, const char *target, uint8_t *buffer) {
    if (entry->encrypted && (password == NULL || password[0] == 0)) {
        return AYU_UNZIP_PASSWORD;
    }
    const int32_t broken = entry->encrypted ? AYU_UNZIP_PASSWORD : AYU_UNZIP_CORRUPT;
    if (unzOpenCurrentFilePassword(zip, entry->encrypted ? password : NULL) != UNZ_OK) {
        unzCloseCurrentFile(zip);
        return broken;
    }
    int file = open(target, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0644);
    if (file < 0) {
        unzCloseCurrentFile(zip);
        return AYU_UNZIP_NOT_WRITTEN;
    }
    int32_t result = AYU_UNZIP_DONE;
    uint64_t total = 0;
    while (result == AYU_UNZIP_DONE) {
        int count = unzReadCurrentFile(zip, buffer, AYU_UNZIP_BUFFER);
        if (count < 0) {
            result = broken;
        } else if (count == 0) {
            break;
        } else {
            total += (uint64_t)count;
            if (total > entry->size) {
                result = broken;
            } else if (!ayu_unzip_write(file, buffer, (size_t)count)) {
                result = AYU_UNZIP_NOT_WRITTEN;
            }
        }
    }
    if (unzCloseCurrentFile(zip) != UNZ_OK && result == AYU_UNZIP_DONE) {
        result = broken;
    }
    if (result == AYU_UNZIP_DONE && total != entry->size) {
        result = broken;
    }
    if (close(file) != 0 && result == AYU_UNZIP_DONE) {
        result = AYU_UNZIP_NOT_WRITTEN;
    }
    if (result != AYU_UNZIP_DONE) {
        unlink(target);
    }
    return result;
}

int32_t ayu_unzip(const char *archive, const char *password, void *context, AyuUnzipVisitor visitor) {
    unzFile zip = unzOpen(archive);
    if (zip == NULL) {
        return AYU_UNZIP_NOT_ARCHIVE;
    }
    char *name = malloc((size_t)UINT16_MAX + 1);
    char *target = malloc(PATH_MAX);
    uint8_t *buffer = malloc(AYU_UNZIP_BUFFER);
    int32_t result = name != NULL && target != NULL && buffer != NULL ? AYU_UNZIP_DONE : AYU_UNZIP_NOT_WRITTEN;
    int status = result == AYU_UNZIP_DONE ? unzGoToFirstFile(zip) : UNZ_END_OF_LIST_OF_FILE;
    while (status == UNZ_OK) {
        unz_file_info64 info;
        memset(&info, 0, sizeof(info));
        memset(name, 0, (size_t)UINT16_MAX + 1);
        if (unzGetCurrentFileInfo64(zip, &info, name, UINT16_MAX, NULL, 0, NULL, 0) != UNZ_OK) {
            result = AYU_UNZIP_CORRUPT;
            break;
        }
        AyuUnzipEntry entry;
        entry.name = name;
        entry.size = info.uncompressed_size;
        entry.encrypted = (info.flag & MZ_ZIP_FLAG_ENCRYPTED) != 0;
        entry.link = (info.version >> 8) == 3 && ((info.external_fa >> 16) & S_IFMT) == S_IFLNK;
        target[0] = 0;
        int32_t action = strlen(name) == info.size_filename ? visitor(context, &entry, target, PATH_MAX) : -1;
        if (action < 0) {
            result = AYU_UNZIP_STOPPED;
            break;
        }
        if (action > 0) {
            result = target[0] != 0 && !entry.link ? ayu_unzip_entry(zip, &entry, password, target, buffer) : AYU_UNZIP_NOT_WRITTEN;
            if (result != AYU_UNZIP_DONE) {
                break;
            }
        }
        status = unzGoToNextFile(zip);
    }
    if (result == AYU_UNZIP_DONE && status != UNZ_OK && status != UNZ_END_OF_LIST_OF_FILE) {
        result = AYU_UNZIP_CORRUPT;
    }
    free(name);
    free(target);
    free(buffer);
    unzClose(zip);
    return result;
}
