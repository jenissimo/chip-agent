// Register-only differential probe. One trace per process, raw interleaved s16.
#include "native/chips/opl/opl.h"
#include "native/chips/ym2612/ym2612.h"
#include <cstdio>
#include <cstdlib>

int main(int argc, char **argv) {
    if (argc != 3)
        return 1;
    PMYM2612State ym = {};
    PMOplState opl = {};
    const int model = std::atoi(argv[1]);
    const bool opn = model == 2612;
    const PMChipBackend &chip = opn ? pm_ym2612_backend : pm_opl_backend;
    void *state = opn ? (void *)&ym : (void *)&opl;
    if (!(opn ? pm_ym2612_construct(state) : pm_opl_construct(state, model)))
        return 2;
    FILE *file = std::fopen(argv[2], "wb");
    if (!file)
        return 3;
    chip.reset(state);
    int reg, value;
    while (std::scanf("%d %d", &reg, &value) == 2) {
        if (reg >= 0)
            chip.write(state, reg, value);
        else if (reg == -2)
            chip.set_mute(state, value);
        else
            for (int i = 0; i < value; ++i) {
                int32_t l, r;
                chip.step(state, opn ? 144 : model == PM_OPL2 ? 72 : 288, &l, &r);
                int16_t out[] = {(int16_t)l, (int16_t)r};
                if (std::fwrite(out, sizeof(out), 1, file) != 1)
                    return 4;
            }
    }
    if (opn)
        pm_ym2612_destroy(state);
    else
        pm_opl_destroy(state);
    return std::fclose(file);
}
