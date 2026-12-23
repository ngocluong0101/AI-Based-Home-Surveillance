/*
 * @author: Ngoc Luong <ngocluongg0101@gmail.com>
 */

#include <stddef.h>

#include "source_uri.h"
#include "test_util.h"

void test_source_uri_tells_cameras_from_files(void)
{
    CHECK(source_uri_is_rtsp("rtsp://10.0.0.5/s") == 1);
    CHECK(source_uri_is_rtsp("rtsps://10.0.0.5/s") == 1);
    CHECK(source_uri_is_rtsp("RTSPS://10.0.0.5/s") == 1);
    CHECK(source_uri_is_rtsp("file:///videos/rtsp://x.mp4") == 0);
    CHECK(source_uri_is_rtsp("rtspx://h/s") == 0);
    CHECK(source_uri_is_rtsp("rtsp") == 0);
    CHECK(source_uri_is_rtsp("") == 0);
    CHECK(source_uri_is_rtsp(NULL) == 0);
}
