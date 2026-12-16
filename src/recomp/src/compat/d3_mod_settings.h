#pragma once

#include <stddef.h>
#include <string.h>

static inline int d3_mod_text_on(const char * value)
{
    if (!value)
    {
        return 0;
    }
    while (*value == ' ' || *value == '\t' || *value == '\r' || *value == '\n')
    {
        value++;
    }
    size_t n = strlen(value);
    while (n && (value[n - 1] == ' ' || value[n - 1] == '\t' || value[n - 1] == '\r' || value[n - 1] == '\n'))
    {
        n--;
    }
    if (!n || (n == 1 && (value[0] == '0' || value[0] == '-')))
    {
        return 0;
    }
    static const char * const kOff[] = {"off", "false"};
    int i;
    for (i = 0; i < 2; i++)
    {
        const size_t m = strlen(kOff[i]);
        if (n != m)
        {
            continue;
        }
        size_t k = 0;
        for (; k < m; k++)
        {
            char a = value[k];
            if (a >= 'A' && a <= 'Z')
            {
                a = (char)(a + ('a' - 'A'));
            }
            if (a != kOff[i][k])
            {
                break;
            }
        }
        if (k == m)
        {
            return 0;
        }
    }
    return 1;
}

#ifdef __cplusplus
extern "C" {
#endif

const char * d3_mod_str(const char * name);

int d3_mod_int(const char * name, int fallback);
float d3_mod_float(const char * name, float fallback);

int d3_mod_on(const char * name);

int d3_mod_has(const char * name, const char * item);

const char * d3_mod_start_str(const char * name);
int d3_mod_start_int(const char * name, int fallback);
int d3_mod_start_on(const char * name);
int d3_mod_start_has(const char * name, const char * item);

int d3_mod_start_dim(const char * name, int index, int fallback);

void d3_mod_set(const char * name, const char * value);

void d3_mod_override(const char * name, const char * value);

void d3_mod_set_item(const char * name, const char * item, int on);

unsigned d3_mod_generation(void);

void d3_mods_started_ok(void);
void d3_mods_clean_exit(void);
int d3_mods_reverted(void);

int d3_season_rotation(int * season, int * days_left);

void d3_mod_open_menu(int controller);

int d3_mod_menu_ready(void);

void D3ModOpenModsMenu(int controller, int fromPause);

#ifdef __cplusplus
}
#endif
