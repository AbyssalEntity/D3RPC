// D3RPC's shared on/off rule for settings text.
// This is an add-only file: upstream d3_mod_settings.h stays unchanged.
#ifndef D3RPC_SETTINGS_H
#define D3RPC_SETTINGS_H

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

#endif
