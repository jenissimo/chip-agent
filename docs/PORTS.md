# Выбор платформы

Обычный build создаёт PM01. Этот файл поддерживает генерацию на лету в C, в Playdate-адаптере и в WebAssembly. Другая возможность — собрать компактный трек для уже работающего драйвера GBM.

```powershell
python -m pmusic build examples/portable.pm build/demo-dmg.gbm --target dmg --allow-lossy
python -m pmusic build examples/portable.pm build/demo-pd.gbm --target playdate --allow-lossy
python -m pmusic build examples/lanterns.pm build/lanterns-pd.gbm --target playdate --freeze-seed 41 --allow-lossy
python pmusic/gbm_core/build.py
build/gbm-render.exe build/demo-dmg.gbm build/demo-dmg.wav --seconds 4
build/gbm-render.exe build/demo-dmg.gbm build/coin-dmg.wav --sfx 0
```

Профиль dmg направляет два pulse на PU1/PU2, triangle на CH3, noise на CH4. Профиль playdate создаёт GBM2 для Vox. Ядро GBM3 и GBM4 с внешними банками поддерживает [совместимый рендерер](../pmusic/gbm_core/README.md). В GBM эффект временно занимает канал. В PM01 у эффектов выделенные слоты.

Без --allow-lossy сборка сообщает о необходимом округлении уровней или времени. С флагом читайте JSON losses, mapping и semantics. Тактовая сетка GBM1/2 даёт погрешность BPM. Для шума номер ноты выбирает форму шума. Несовместимые дорожки требуют явной переаранжировки. --freeze-seed фиксирует один проход музыкального порядка по исходному RNG, после чего вариации перестают меняться. Эффекты сохраняются без изменений, вероятностные эффекты для GBM придётся переписать. Для проверки фиксированного варианта можно указать .pmb без --target.

## Демо и дополнительные проверки

```powershell
python web/build.py
python tests/browser_audio.py
python ports/playdate/build.py --out build/playdate/m5
bun tests/kranker.ts ../playdate-emu build/playdate/m5/ProcMusicM5.pdx
python tests/verify_kranker.py build/playdate/m5/ProcMusicM5.pdx
bun ports/dmg/bench.ts ../gameboy-lab build/demo-dmg.gbm --sfx
```

- [Web](../web/README.md) требует LLVM. Тест браузера дополнительно требует Python Playwright и Chrome. Он проверяет OfflineAudioContext и два запуска/остановки демо через временный сервер на loopback.
- [Playdate](../ports/playdate/README.md) требует SDK и ARM GCC. Путь к компилятору можно переопределить через --gcc. Для сравнения нужен собранный web/pdweb.wasm в локальном Kranker. Тест запускает ARM-код в режиме Rev. B, сохраняет build/kranker.f32le и проверяет его относительно native PM01. В тестовой сборке выход микшера масштабирован на 0,5. Проверка создаёт WAV с исходной громкостью эмулятора.
- Для Game Boy нужны готовые music-box.gb, music-box.noi и binjgb из Game Boy Lab. Тест через cart RAM принимает до 8192 байт и оценивает DIV в M-циклах с погрешностью ±32. Это ограничение загрузчика для проверки, а не размер формата.

## Протокол для физического устройства

[Автономные сборки, команды проверки и форма журнала](DEVICE_BENCH.md) для Game Boy и Playdate.

Зафиксировать модель и ревизию консоли, версию SDK, контрольную сумму бинарника и файла музыки. Проверить запуск, повтор, одновременные эффекты и остановку. На Game Boy снять DIV за 1200 кадров с такой же частотой эффектов, указать среднее, p99 и максимум. На Playdate снять нагрузку callback и число пропусков на устройстве при одном и двух эффектах. Сопоставлять результаты только при одинаковом сценарии и ревизии. Эмуляторные данные хранить отдельно.
