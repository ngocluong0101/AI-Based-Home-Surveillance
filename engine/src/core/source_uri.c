/*
 * @author: Ngoc Luong <ngocluongg0101@gmail.com>
 */

#include "source_uri.h"

#include <stddef.h>
#include <strings.h>

int source_uri_is_rtsp(const char *uri)
{
    return uri != NULL && (strncasecmp(uri, "rtsp://", 7) == 0 || strncasecmp(uri, "rtsps://", 8) == 0);
}
