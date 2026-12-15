# GameEngine: Genetic Algorithm Platformer on ESP32-S3

A 2D obstacle-jumping game written in C for the ESP32-S3, with a hand-written SPI/DMA display driver and a genetic algorithm that trains agents to clear randomly generated levels. Training runs headlessly on the chip itself, then the evolved agents play their levels live on a physical LCD.

The same training code also builds and runs on a Linux PC through a small host benchmark, which makes it possible to test the algorithm over hundreds of seeded runs and measure it with real numbers.

No Arduino libraries and no ML frameworks. Just ESP-IDF, FreeRTOS, and C.

## What it does

1. **Generates random obstacle courses.** Obstacle heights are random (40 to 124 pixels), with guaranteed empty tiles at the start and end and at least three empty tiles between obstacles.
2. **Evolves a population of 50 agents per map.** Each agent's DNA is one jump decision per map tile (none, low, medium, high). Agents are simulated without rendering, using the same physics and collision code as the live game.
3. **Selects, crosses over, and mutates.** The top half of the population is kept each generation. The bottom half is rebuilt with two-point crossover from elite parents, followed by mutation. Training stops when the best agent reaches the target fitness or after 2500 generations.
4. **Trains ten champions, then plays them back.** At boot the chip trains one champion on each of ten different maps. Each champion stores the map it was trained on. The display then plays the champions one after another on an ILI9341 TFT over SPI with DMA and double-buffered frames, with an end screen between runs.

## Technical highlights

- **Hand-written display driver.** SPI bus setup, panel bring-up, and frame transfer are done directly against ESP-IDF's LCD APIs. A binary semaphore, given from the DMA completion ISR, makes sure the CPU never writes into a buffer the display is still reading.
- **No shared globals between modules.** The ISR receives the semaphore through the driver's `user_ctx` pointer, and loop state such as `camera_x` is passed by pointer. Each module only touches what it is handed.
- **One code path for training and playback.** Jump physics, collision, and fitness live in `game.c` and are used by both the headless simulator and the live loop, so the agent trains on the real game rather than an approximation.
- **Fitness shaped by the physics.** An agent earns +100 for each obstacle it clears, loses 1 point per tick spent in the air (which favors the lowest jump that works), and gets a one-time +1000 for reaching the end of the map.
- **Adaptive mutation.** Every 100 generations the trainer checks whether the best distance has improved. After three checks with no progress it raises the mutation rate by 2 percentage points, up to 10%, and resets it to 1% once progress resumes.
- **Training cost cut in half.** Elite agents keep their DNA between generations, and simulation is deterministic, so only the rebuilt half of the population is re-simulated each generation.
- **Real embedded constraints.** Frame buffers live in PSRAM (`heap_caps_malloc` with `MALLOC_CAP_SPIRAM`). The RNG is a small xorshift32 generator that seeds itself from the hardware RNG on first use.
- **Debugged on hardware.** Running thousands of generations in one task tripped the FreeRTOS task watchdog. The fix was a short yield (`vTaskDelay(1)`) every 50 generations, not disabling the watchdog.

## Host benchmark

`host_bench/` compiles the real `game.c`, `genetic_algorithm.c`, and `prng.c` with `gcc` on Linux. Small stub headers stand in for the ESP-IDF and FreeRTOS APIs, and the RNG seed comes from the command line, so every run is reproducible. Each run trains one agent and prints a single `RESULT` line (seed, fitness, distance, whether the champion died, generations, training time, and more).

`host_bench/run_bench.py` runs many seeds and prints a summary. Each seed runs as a separate process, so runs can go in parallel without sharing memory.

```
make -C host_bench
python3 host_bench/run_bench.py [-s N] [-j M]
```

Defaults: 20 seeds, and one parallel job per logical CPU.

### What it found

- **A real bug.** In some runs the champion did not hold the map it was trained on. The map was copied before the final sort, which could move a new best agent to index 0 without its map. The benchmark showed it in 2 of 20 seeds before the fix and 0 of 20 after.
- **Parallel runs.** 40 seeds take 35.7 s with one job and 10.8 s with eight jobs on a 4-core, 8-thread laptop, with an identical summary. The identical summary confirms that seeded runs are deterministic.
- **Where training failed.** Over 100 seeds, the champion died in 27% of maps. Every failure happened on a map whose tallest obstacle was 125 to 129 pixels high. Maps with such an obstacle failed about 47% of the time (27 of 58), and maps without one never failed (0 of 42). The agent decides whether to jump once per tile (30 pixels), but for a 129-pixel obstacle the window of valid jump points was only 16 pixels wide, so it could fall between two decision points. A stronger jump would widen the window, but the character would leave the top of the screen. Capping obstacle height at 124 fixed it: 0 of 100 seeds failed.

## Project layout

| File | Responsibility |
|---|---|
| `main/main.c` | `app_main`: setup, training ten champions, then the live render loop |
| `main/configs.h` | Shared constants (screen, colors, physics, population sizes) and the jump enum |
| `main/game.c/.h` | Map generation, collision, jump physics, fitness (safe to call without a display) |
| `main/genetic_algorithm.c/.h` | `Agent` type, population handling, selection, crossover, mutation |
| `main/render.c/.h` | Drawing, frame buffers, the DMA completion callback, game-over screen |
| `main/lcd_setup.c/.h` | SPI bus, LCD IO layer, and ILI9341 panel initialization |
| `main/prng.c/.h` | xorshift32 random number generator behind a single `get_random_num()` |
| `host_bench/bench_main.c` | Host benchmark: trains one agent for a given seed and prints a `RESULT` line |
| `host_bench/stubs/` | Stand-ins for the ESP-IDF and FreeRTOS headers the training code needs |
| `host_bench/run_bench.py` | Runs many seeds in parallel and summarizes the results |

## Hardware

- ESP32-S3 with PSRAM
- 2.8" ILI9341 TFT, 320x240, SPI
- ESP-IDF v6.0.1

| LCD signal | GPIO |
|---|---|
| MOSI | 15 |
| SCLK | 16 |
| CS | 5 |
| DC | 7 |
| RST | 6 |

SPI clock is 40 MHz.

## Build and run

On the board:

```
idf.py build flash monitor
```

The serial monitor prints best fitness and distance every 100 generations during training. When all ten champions are trained, the display plays them one after another.

## Roadmap

- [ ] Split the work across both cores of the ESP32-S3, with before and after measurements, so training no longer blocks playback.
- [ ] Diversity mechanisms such as random immigrants, to reduce premature convergence on harder maps.

## What I would do differently

The population size, mutation rates, and generation cap were first tuned by hand against training time on the real hardware. The host benchmark now makes it possible to tune them from data over many seeded runs instead, and it already caught a bug that checking by eye had missed. I would build that kind of measurement tool earlier, before tuning anything.
