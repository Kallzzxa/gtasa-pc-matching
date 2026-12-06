#ifndef GTASA_WEB_VORBISFILE_H
#define GTASA_WEB_VORBISFILE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef int64_t ogg_int64_t;

#define OV_EREAD -128
#define OV_ENOSEEK -138

typedef struct {
    size_t (*read_func)(void *ptr, size_t size, size_t nmemb, void *datasource);
    int (*seek_func)(void *datasource, ogg_int64_t offset, int whence);
    int (*close_func)(void *datasource);
    long (*tell_func)(void *datasource);
} ov_callbacks;

typedef struct vorbis_info {
    int version;
    int channels;
    long rate;
    long bitrate_upper;
    long bitrate_nominal;
    long bitrate_lower;
    long bitrate_window;
    void *codec_setup;
} vorbis_info;

typedef struct OggVorbis_File {
    char opaque[0x2d0];
} OggVorbis_File;

int ov_open_callbacks(void *datasource, OggVorbis_File *vf, const char *initial, long ibytes, ov_callbacks callbacks);
int ov_clear(OggVorbis_File *vf);
vorbis_info *ov_info(OggVorbis_File *vf, int link);
long ov_read(OggVorbis_File *vf, char *buffer, int length, int bigendianp, int word, int sgned, int *bitstream);
int ov_time_seek(OggVorbis_File *vf, double pos);
double ov_time_tell(OggVorbis_File *vf);
double ov_time_total(OggVorbis_File *vf, int i);

#ifdef __cplusplus
}
#endif

#endif
