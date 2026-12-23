/*
 * @author: Ngoc Luong <ngocluongg0101@gmail.com>
 */

/* source_uri.h - what kind of source a camera address names. Pure C. */
#ifndef SOURCE_URI_H
#define SOURCE_URI_H

/* 1 for a network camera (rtsp:// or rtsps://, any case), which reconnects; 0 for anything else (a file, which ends). */
int source_uri_is_rtsp(const char *uri);

#endif /* SOURCE_URI_H */
