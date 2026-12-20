# ChipAgent

[English](README.md) · [Лицензия MIT](LICENSE)

[ChipAgent Studio · банки и гибридные треки](docs/STUDIO.md) · [Playdate Full и Eco](docs/PLAYDATE_PROFILES.md) · [Исходные замеры](docs/PLAYDATE_RESULTS.md)

[Tracker FX](docs/TRACKER_FX.md) · [Партитуры Zoo II](examples/zoo2)

[Chip Zoo](zoo/README.md) — автономная браузерная коллекция из 18 композиций для девяти профилей с микшером и живой игровой сценой. Для сборки выполните `python zoo/build.py`, затем откройте `build/zoo/index.html`.

[Руководство для агента](docs/AGENT_WORKFLOW.md) · [M4 · диагностика и стемы](docs/M4.md) · [M5 · переносимость](docs/M5.md) · [M6 · чипы](docs/M6.md) · [M7 · режиссура](docs/M7.md)

Текстовые партитуры и SFX для агентов и разработчиков игр. CLI на Python, проигрыватель PM01/PM02 на C99, отдельные модели чипов, совместимость с GBM 1–4. [Спецификация](docs/SPEC.md) · [Ревью M1–M7](docs/REVIEW.md) · [Ядро GBM](pmusic/gbm_core/README.md) · [Порты](docs/PORTS.md).

## От мотива до игровой сцены

Для игры начните с [Fortress](examples/fortress/game.json). Один мотив проходит через разведку, тревогу, бой и победу. [Руководство по сценам](docs/SCENE.md) описывает параметры, запись событий, сохранения и экспорт. [Язык композиции](docs/COMPOSITION.md) позволяет писать ступенями и мотивами. Сгенерированный трекерный текст можно редактировать вручную.

```powershell
python -m pmusic scene play examples/fortress/game.json
python -m pmusic scene render examples/fortress/game.json build/fortress.mp3
python -m pmusic expand examples/compass.pma build/compass.pm --seed 42
python -m pmusic play examples/compass.pma --seed 42 --sfx flare@3
```

## Запуск

Python 3.11+, без пакетов pip. Для PM01 нужен C-компилятор (проверено с LLVM Clang на Windows x64). Можно задать CC или открыть Developer PowerShell для MSVC. Общая библиотека собирается при первом рендере. Для live нужен ffplay, для сжатия — ffmpeg в PATH. WAV пишется средствами Python.

```powershell
python -m pmusic check examples/lanterns.pm
python -m pmusic build examples/lanterns.pm build/lanterns.pmb
python -m pmusic play build/lanterns.pmb --seed 41 --sfx coin@6
python -m pmusic render examples/lanterns.pm build/lanterns.wav --seconds 35.555556 --seed 41 --sfx coin@6 --sfx step@12
python -m pmusic render examples/lanterns.pm build/lanterns.mp3 --seconds 35.555556 --seed 41 --sfx coin@6 --sfx step@12
python -m pmusic render examples/fx.pm build/ui.wav --seconds 1 --sfx confirm --sfx cancel@0.5
```

play без --seconds крутится до Ctrl+C. render требует длительность, заменяет указанный файл после успешного рендера. Допустимы WAV, MP3, FLAC, OGG. --rate принимает 22050, 44100 и 48000 Гц. --mute-music оставляет только эффекты. Позиции --sfx задаются в секундах от начала. Для интерактивного запуска во время игры используйте C API.

## Первая партитура

```text
tempo 112
rows 8
voice lead triangle 85
pattern A
  lead D5 . F5 A5 . E5?40 D5 -
end
play A
sfx coin pulse 35 5 40
  A5 D6 A6 -
end
```

У каждой дорожки одна форма волны (triangle, pulse, saw, noise) и громкость 0–100. Числа после формы в sfx — громкость, приоритет и шаг в мс. [Полный пример](examples/lanterns.pm) и [отдельный банк эффектов](examples/fx.pm).

## Встраивание

Добавьте native/pm.c и native/pm.h в C99-проект. Передайте содержимое .pmb, сохраните его в памяти. Используйте отдельный PM на экземпляр. Вызывайте функции последовательно из одного потока. Очередь команд между игрой и аудиопотоком обеспечивает хост.

```c
#include "pm.h"

static PM player;
int load_score(const uint8_t *data, size_t length) {
    return pm_init(&player, data, length, 44100, 41);
}

void audio_callback(int16_t *out, uint32_t frames, int coin) {
    if (coin) pm_sfx(&player, "coin");
    pm_render(&player, out, frames);
}
```

Запускайте callback только после успешной загрузки. pm_sfx возвращает 0 для неизвестного имени или при занятых слотах с таким же или более высоким приоритетом. pm_music(&player, 0) плавно убирает музыку, сохраняя ход времени. Выход PM01 — два одинаковых канала. Микс содержит запас по громкости.

## Проверки

Примеры экспорта в GBM1 и GBM2, запуска ARM-демо и WebAssembly собраны в [руководстве по платформам](docs/PORTS.md). Для полного набора тестов требуются LLVM с wasm-ld и Node.js.

```powershell
python -m unittest discover -s tests -v
python pmusic/gbm_core/test.py
python bench.py
```

Для пересборки вручную используйте python -m pmusic native. Исходный GBM-код и тестовая композиция распространяются по [MIT](pmusic/gbm_core/LICENSE).
## Инструменты для музыки и эффектов

[Glass Harbour](examples/glass.pm) использует один стеклянный тембр для мелодии и pearl. Сборщик автоматически выбирает PM02, если есть instrument. Старые треки остаются PM01. [Бинарный контракт и правила шагов](docs/M6.1.md).

```powershell
python -m pmusic render examples/glass.pm build/glass.wav --bars 1-8 --seed 41 --sfx pearl@7
python -m pmusic play examples/glass.pm --sfx pearl@7
python ports/playdate/build.py --glass
```

В C можно исключить таблицы через PM_NO_PATCHES во всех единицах трансляции. Такой плеер принимает только PM01. Для PM02 на Playdate используйте нативный адаптер. Конвертеры в GBM не поддерживают таблицы PM02.

## Чиповые партитуры

[SID 6581/8580](docs/SID.md) · [пример Breakwater](examples/breakwater.pmc) · [замеры и сравнение](docs/REVIEW.md)

```powershell
python -m pmusic play examples/breakwater.pmc --sfx buoy@5
python -m pmusic render examples/breakwater.pmc build/breakwater.flac --bars 1-8
```

[YM2612 + Sega PSG](docs/GENESIS.md) · [пример Overpass](examples/overpass.pmc). Для FM нужен C++17, можно задать CXX. [Ядра YM2612, OPL2 и OPL3](docs/FM_PARITY.md) входят в ChipAgent и собираются без внешних библиотек синтеза.

```powershell
python -m pmusic play examples/overpass.pmc --sfx shift@3
python -m pmusic render examples/overpass.pmc build/overpass.wav --bars 1-8 --sfx shift@3
python -m pmusic trace examples/overpass.pmc --bars 1-4 > build/overpass.txt
python bench_chips.py genesis
```

[NES 2A03](docs/NES.md) · [Switchyard](examples/switchyard.pmc) · [OPL2/3](docs/OPL_TRACKER.md) · [Cathedral для OPL2](examples/cathedral2.pmc) · [Cathedral для OPL3](examples/cathedral.pmc)

```powershell
python -m pmusic play examples/switchyard.pmc --sfx latch@2
python -m pmusic render examples/cathedral.pmc build/cathedral.wav --bars 1-8 --sfx seal@4
```

Для регистрового проигрывания в игре используйте [stream.h](native/chips/stream.h). Подключайте ровно один backend в каждой сборке библиотеки. Варианты по умолчанию SID, с PM_GENESIS связка YM2612 и Sega PSG, с PM_NES чип 2A03, с PM_OPL одна из двух моделей Yamaha. Списки исходников в [chipstream.py](pmusic/chipstream.py). Передавайте нулевой буфер размера pm_stream_size, вызывайте init/close вне аудиопотока и сохраняйте жизнь внешних буферов. На вход render подаются только записи текущего блока в абсолютных кадрах. Максимум 1024 кадра за вызов. Для сбора записей предназначен trace. Начинайте с первого такта и сохраняйте sample rate, модель, тактовую частоту и банк DPCM.
