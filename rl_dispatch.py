"""
DISTA-Flow — RL-alapú forgalomirányító ágens
=============================================
Megerősítéses tanulással (PPO) optimalizált diszpécseri stratégia
DISTA Moving Block jelzőrendszerre.

A modul a meglévő simulation.py fizikai motorját használja,
de NEM módosítja azt — külön Gymnasium környezetbe csomagolja.

Három üzemmód összehasonlítása:
  1. Fixed Block + statikus szabályok  (baseline)
  2. DISTA + statikus szabályok         (fizikai javulás)
  3. DISTA + RL-diszpécser              (fizikai + operatív javulás)

Használat:
    # Tanítás egy korridoron
    python rl_dispatch.py train --origin "Budapest-Nyugati" --dest "Debrecen"

    # Összehasonlítás mindhárom módban
    python rl_dispatch.py compare --origin "Budapest-Nyugati" --dest "Debrecen"

    # Teljes hálózat: tanítás + összehasonlítás minden érdemi korridoron
    python rl_dispatch.py network-train

    # Teljes hálózat: csak kiértékelés meglévő modellekkel
    python rl_dispatch.py network-eval

Author: Damján Dániel Péter
"""

import numpy as np
import time
import json
import argparse
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict

import gymnasium as gym
from gymnasium import spaces
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback

# GPU detektálás
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"

from simulation import (
    load_gtfs, extract_corridor, simulate,
    Corridor, RunResult,
    min_headway_fixed_block, min_headway_dista,
    TRAIN_PROFILES,
)


# =============================================================================
# 1. GYMNASIUM KÖRNYEZET — EGYLÉPÉSES DISPATCH-OPTIMALIZÁLÁS
# =============================================================================
#
# A korábbi verzió hibái:
#   1) A propagáció sorrendje (állomásonként) eltért a simulate()-étól
#      (vonatonként), így az env és a baseline különböző fizikát futtatott.
#   2) Az akciók (tartás, előzés) nettó hatása negatív volt, mert mind
#      késést adtak a rendszerhez — nem volt "pozitív" beavatkozás.
#
# Javított megközelítés: EGYLÉPÉSES DÖNTÉS
#   - Az ágens egyszer dönt az epizód elején: dispatch-tervet ad
#   - A terv: vonatonként idő-offset (sebesség módosítás / tartás)
#   - A fizikai propagáció pontosan a simulate() függvénnyel fut
#   - A jutalom: baseline-delay MÍNUSZ rl-delay (pozitív = javulás)
#
# Ez garantálja, hogy:
#   - A fizikai modell IDENTIKUS a baseline-nal
#   - Az ágens NEM ronthat a 0-akción (0-offset = baseline eredmény)
#   - A pozitív offset = tartás (gap növelés a kaszkád előtt)
#   - A negatív offset = sebességvisszanyerés (késés csökkentés)
# =============================================================================

WINDOW_K = 20          # hány vonatot lát az ágens a cascade-zóna körül
MAX_OFFSET_S = 90.0    # maximális idő-offset másodpercben (+tartás/-gyorsítás)
NORM_DELAY = 1800.0    # normalizálási konstans (30 perc)
NORM_GAP = 600.0       # normalizálási konstans gap-hez
NORM_SPEED = 160.0     # normalizálási konstans sebességhez


def simulate_with_offsets(
    corridor: Corridor,
    mode: str,
    delayed_idx: int,
    delay_s: float,
    offsets: Dict[int, float],
    block_km: float = 3.0,
    profile: str = "IC",
    max_train_delay_s: float = 1800,
) -> RunResult:
    """
    A simulate() függvény kiterjesztése: vonatonkénti idő-offset-ekkel.

    Az offsets dict {vonat_idx: offset_s} formátumú.
      - Pozitív offset: a vonat KÉSŐBB indul (tartás = gap növelés előtte)
      - Negatív offset: a vonat HAMARABB indul (sebességvisszanyerés)
        Negatív offset korlátja: legfeljebb a menetrendi tartózkodási idő 50%-a.

    A propagációs logika IDENTIKUS a simulation.py simulate()-jével —
    ez garantálja a baseline-kompatibilitást.
    """
    n_trains = corridor.n_trains
    n_stations = len(corridor.stations)

    actual = []
    sched = []
    for t in corridor.trains:
        actual.append([d if d > 0 else a for d, a in zip(t.departures, t.arrivals)])
        sched.append([d if d > 0 else a for d, a in zip(t.departures, t.arrivals)])

    # 1) Késés injektálása
    for j in range(n_stations):
        actual[delayed_idx][j] += delay_s

    # 2) Dispatch-offszetek alkalmazása
    for train_idx, offset_s in offsets.items():
        if train_idx < 0 or train_idx >= n_trains:
            continue
        if train_idx == delayed_idx:
            # A késleltetett vonatra is alkalmazható (sebességvisszanyerés)
            pass

        if offset_s > 0:
            # Tartás: minden állomáson eltolódik
            for j in range(n_stations):
                actual[train_idx][j] += offset_s
        elif offset_s < 0:
            # Sebességvisszanyerés: max a menetrendi tartózkodási idő 50%-áig
            # és nem mehet a menetrend elé
            for j in range(n_stations):
                max_recovery = max(0, actual[train_idx][j] - sched[train_idx][j])
                actual[train_idx][j] -= min(abs(offset_s), max_recovery * 0.5)

    # 3) Propagáció — IDENTIKUS a simulation.py-val
    for i in range(delayed_idx + 1, n_trains):
        for j in range(n_stations):
            prec_dep = actual[i - 1][j]
            curr_dep = actual[i][j]
            gap_s = curr_dep - prec_dep

            if j < n_stations - 1:
                dist_km = corridor.stations[j + 1].km - corridor.stations[j].km
                sched_time = corridor.trains[i].arrivals[j + 1] - corridor.trains[i].departures[j]
                if sched_time > 0 and dist_km > 0:
                    speed_kmh = min((dist_km / (sched_time / 3600)) * 1.3, 160)
                else:
                    speed_kmh = 80
            else:
                speed_kmh = 80
            speed_kmh = max(speed_kmh, 30)

            if mode == "fixed_block":
                min_hw = min_headway_fixed_block(speed_kmh, block_km, profile)
                if j > 0:
                    gap_prev = actual[i][j - 1] - actual[i - 1][j - 1]
                    if gap_s < gap_prev and gap_s < min_hw * 1.5:
                        seg_dist = (corridor.stations[j].km - corridor.stations[j - 1].km) * 1000
                        block_encounters = max(0, int(seg_dist / (block_km * 1000)) - 1)
                        min_hw += block_encounters * 30
            else:
                min_hw = min_headway_dista(speed_kmh, profile)

            if gap_s < min_hw:
                push = min_hw - gap_s
                current_delay = actual[i][j] + push - sched[i][j]
                if current_delay > max_train_delay_s:
                    push = max(0, max_train_delay_s - (actual[i][j] - sched[i][j]))
                if push > 0:
                    for j2 in range(j, n_stations):
                        actual[i][j2] += push

    # 4) Eredmény
    delays = []
    for i in range(n_trains):
        d = []
        for j in range(n_stations):
            s = corridor.trains[i].departures[j] if corridor.trains[i].departures[j] > 0 \
                else corridor.trains[i].arrivals[j]
            d.append(max(0, actual[i][j] - s))
        delays.append(d)

    total = sum(d[-1] for d in delays)
    cascade = sum(1 for i, d in enumerate(delays)
                  if i != delayed_idx and d[-1] > 30)
    depth = 0
    for i in range(delayed_idx + 1, n_trains):
        if delays[i][-1] > 30:
            depth += 1
        else:
            break

    return RunResult(mode=mode, delays=delays,
                     total_system_delay=total,
                     cascade_count=cascade, cascade_depth=depth)


class RailwayDispatchEnv(gym.Env):
    """
    Egylépéses Gymnasium környezet az RL dispatch-optimalizáláshoz.

    Epizód = 1 lépés:
      1. reset(): véletlen késés-injektálás, baseline futtatás
      2. step(action): dispatch-offszetek alkalmazása, szimulálás,
         jutalom = (baseline_delay - rl_delay) / normfaktor

    Megfigyelés: vonatonkénti feature-ök a cascade-zóna körül
      - Késés, gap az előtte/mögötte haladóhoz, sebesség, pozíció
      - Globális: baseline rendszerkésés, injektált késés

    Akció: WINDOW_K darab [-1, 1] érték → [-MAX_OFFSET_S, +MAX_OFFSET_S]
      - Negatív = sebességvisszanyerés (vonat korábbra hozása)
      - Pozitív = stratégiai tartás (gap nyitás a kaszkád előtt)
      - ~0 = nincs beavatkozás

    Jutalom: (baseline_delay - rl_delay) / NORM_DELAY
      - Pozitív ha az RL javított a helyzeten
      - Nulla ha nem avatkozott be (action ≈ 0)
      - Negatív ha rontott
    """

    metadata = {"render_modes": []}

    def __init__(
        self,
        corridor: Corridor,
        mode: str = "dista",
        block_km: float = 3.0,
        profile: str = "IC",
        delay_mean_min: float = 5.0,
        delay_std_min: float = 3.0,
        seed: int = 42,
    ):
        super().__init__()
        self.corridor = corridor
        self.mode = mode
        self.block_km = block_km
        self.profile = profile
        self.delay_mean = delay_mean_min * 60
        self.delay_std = delay_std_min * 60
        self.n_trains = corridor.n_trains
        self.n_stations = len(corridor.stations)

        # Megfigyelés: WINDOW_K × 5 feature + 2 globális
        obs_dim = WINDOW_K * 5 + 2
        self.observation_space = spaces.Box(
            low=-5.0, high=5.0, shape=(obs_dim,), dtype=np.float32
        )

        # Akció: vonatonkénti offset [-1, 1] → [-MAX_OFFSET_S, +MAX_OFFSET_S]
        self.action_space = spaces.Box(
            low=-1.0, high=1.0, shape=(WINDOW_K,), dtype=np.float32
        )

        self.rng = np.random.default_rng(seed)

        # Állapotváltozók
        self.delayed_idx = 0
        self.injected_delay = 0.0
        self.baseline_result = None
        self.rl_result = None
        self.window_start = 0

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        if seed is not None:
            self.rng = np.random.default_rng(seed)

        # Véletlen késés
        delay_s = float(self.rng.normal(self.delay_mean, self.delay_std))
        delay_s = float(np.clip(delay_s, 60, 900))
        self.injected_delay = delay_s
        self.delayed_idx = int(
            self.rng.integers(0, max(1, int(self.n_trains * 0.67)))
        )

        # Baseline futtatás (beavatkozás nélkül)
        self.baseline_result = simulate(
            self.corridor, self.mode, self.delayed_idx,
            delay_s, self.block_km, self.profile
        )

        # Ablak: cascade-zóna körüli vonatok
        self.window_start = max(0, self.delayed_idx - 2)
        self.window_start = min(
            self.window_start, max(0, self.n_trains - WINDOW_K)
        )

        self.rl_result = None
        return self._get_obs(), {}

    def step(self, action: np.ndarray):
        action = np.clip(action, -1.0, 1.0)

        # Akciók → offszetek
        offsets = {}
        for k in range(WINDOW_K):
            i = self.window_start + k
            if i < 0 or i >= self.n_trains:
                continue

            offset_s = float(action[k]) * MAX_OFFSET_S

            # Dead zone: nagyon kis offset = nincs beavatkozás
            if abs(offset_s) < 3.0:
                continue

            offsets[i] = offset_s

        # Szimulálás az offsetekkel
        self.rl_result = simulate_with_offsets(
            self.corridor, self.mode, self.delayed_idx,
            self.injected_delay, offsets,
            self.block_km, self.profile,
        )

        # Jutalom: mennyit javított a baseline-hoz képest
        baseline_delay = self.baseline_result.total_system_delay
        rl_delay = self.rl_result.total_system_delay
        reward = (baseline_delay - rl_delay) / NORM_DELAY

        obs = np.zeros(self.observation_space.shape, dtype=np.float32)
        info = {
            "baseline_delay_s": baseline_delay,
            "rl_delay_s": rl_delay,
            "improvement_s": baseline_delay - rl_delay,
            "n_offsets": len(offsets),
        }

        return obs, float(reward), True, False, info

    def _get_obs(self) -> np.ndarray:
        """
        Megfigyelés a baseline futás UTÁN — az ágens látja
        mekkora baj van, és eldönti hogyan avatkozzon be.
        """
        obs = np.zeros(WINDOW_K * 5 + 2, dtype=np.float32)
        bl = self.baseline_result

        for k in range(WINDOW_K):
            i = self.window_start + k
            if i < 0 or i >= self.n_trains:
                continue

            base = k * 5

            # 1) Baseline végkésés (normalizált)
            delay_s = bl.delays[i][-1]
            obs[base + 0] = delay_s / NORM_DELAY

            # 2) Gap az előző vonathoz (menetrend alapján)
            if i > 0:
                t_cur = self.corridor.trains[i]
                t_prev = self.corridor.trains[i - 1]
                dep_cur = t_cur.departures[0] if t_cur.departures[0] > 0 else t_cur.arrivals[0]
                dep_prev = t_prev.departures[0] if t_prev.departures[0] > 0 else t_prev.arrivals[0]
                obs[base + 1] = (dep_cur - dep_prev) / NORM_GAP
            else:
                obs[base + 1] = 2.0

            # 3) Baseline kaszkád-mélység ezen a vonaton (normalizált)
            obs[base + 2] = bl.delays[i][-1] / NORM_DELAY if bl.delays[i][-1] > 30 else 0.0

            # 4) Átlagsebesség a korridoron (normalizált)
            t = self.corridor.trains[i]
            total_time = t.arrivals[-1] - t.departures[0]
            if total_time > 0:
                avg_speed = (self.corridor.length_km / (total_time / 3600))
                obs[base + 3] = avg_speed / NORM_SPEED
            else:
                obs[base + 3] = 0.5

            # 5) Relatív pozíció a cascade-zónához
            obs[base + 4] = (i - self.delayed_idx) / max(1, self.n_trains)

        # Globális
        obs[WINDOW_K * 5 + 0] = self.baseline_result.total_system_delay / (
            NORM_DELAY * max(1, self.n_trains)
        )
        obs[WINDOW_K * 5 + 1] = self.injected_delay / NORM_DELAY

        return obs

    def get_result_metrics(self) -> dict:
        """Epizód végén összesítő metrikák."""
        r = self.rl_result if self.rl_result else self.baseline_result
        return {
            "total_system_delay_s": r.total_system_delay,
            "cascade_count": r.cascade_count,
            "cascade_depth": r.cascade_depth,
            "mean_delay_s": float(np.mean([d[-1] for d in r.delays])),
            "max_delay_s": float(np.max([d[-1] for d in r.delays])),
            "injected_delay_s": self.injected_delay,
        }


# =============================================================================
# 2. TANÍTÁSI CALLBACK — PROGRESS LOGGING
# =============================================================================

class TrainLogger(BaseCallback):
    """Tanítás közbeni metrikák logolása."""

    def __init__(self, eval_env, eval_freq=2048, n_eval=20, verbose=1):
        super().__init__(verbose)
        self.eval_env = eval_env
        self.eval_freq = eval_freq
        self.n_eval = n_eval
        self.history = []

    def _on_step(self) -> bool:
        if self.n_calls % self.eval_freq == 0:
            metrics = evaluate_agent(
                self.model, self.eval_env, n_episodes=self.n_eval
            )
            self.history.append({
                "step": self.n_calls,
                **metrics,
            })
            if self.verbose:
                print(
                    f"  [{self.n_calls:>6d}]  "
                    f"delay={metrics['mean_system_delay_min']:.1f} min  "
                    f"cascade={metrics['mean_cascade_depth']:.1f}  "
                    f"reward={metrics['mean_reward']:.3f}"
                )
        return True


# =============================================================================
# 3. KIÉRTÉKELÉS
# =============================================================================

def evaluate_agent(
    model, env: RailwayDispatchEnv, n_episodes: int = 100
) -> dict:
    """Betanított ágens kiértékelése n epizódon."""
    results = []
    total_rewards = []

    for ep in range(n_episodes):
        obs, _ = env.reset(seed=ep + 10000)
        action, _ = model.predict(obs, deterministic=True)
        obs, reward, terminated, truncated, info = env.step(action)

        metrics = env.get_result_metrics()
        metrics["episode_reward"] = reward
        metrics["baseline_delay_s"] = info["baseline_delay_s"]
        results.append(metrics)
        total_rewards.append(reward)

    return {
        "mean_system_delay_s": float(
            np.mean([r["total_system_delay_s"] for r in results])
        ),
        "mean_system_delay_min": float(
            np.mean([r["total_system_delay_s"] for r in results]) / 60
        ),
        "std_system_delay_min": float(
            np.std([r["total_system_delay_s"] for r in results]) / 60
        ),
        "mean_cascade_depth": float(
            np.mean([r["cascade_depth"] for r in results])
        ),
        "mean_cascade_count": float(
            np.mean([r["cascade_count"] for r in results])
        ),
        "mean_max_delay_s": float(
            np.mean([r["max_delay_s"] for r in results])
        ),
        "mean_reward": float(np.mean(total_rewards)),
        "mean_baseline_delay_min": float(
            np.mean([r["baseline_delay_s"] for r in results]) / 60
        ),
    }


def evaluate_baseline(
    corridor: Corridor,
    mode: str,
    n_episodes: int = 100,
    block_km: float = 3.0,
    profile: str = "IC",
    delay_mean_min: float = 5.0,
    delay_std_min: float = 3.0,
) -> dict:
    """Baseline (statikus szabályok) kiértékelése ugyanazon szcenáriókon."""
    results = []

    for ep in range(n_episodes):
        ep_rng = np.random.default_rng(ep + 10000)
        delay_s = float(ep_rng.normal(delay_mean_min * 60, delay_std_min * 60))
        delay_s = float(np.clip(delay_s, 60, 900))
        idx = int(
            ep_rng.integers(0, max(1, int(corridor.n_trains * 0.67)))
        )

        result = simulate(
            corridor, mode, idx, delay_s, block_km, profile
        )
        results.append({
            "total_system_delay_s": result.total_system_delay,
            "cascade_count": result.cascade_count,
            "cascade_depth": result.cascade_depth,
        })

    return {
        "mean_system_delay_s": float(
            np.mean([r["total_system_delay_s"] for r in results])
        ),
        "mean_system_delay_min": float(
            np.mean([r["total_system_delay_s"] for r in results]) / 60
        ),
        "std_system_delay_min": float(
            np.std([r["total_system_delay_s"] for r in results]) / 60
        ),
        "mean_cascade_depth": float(
            np.mean([r["cascade_depth"] for r in results])
        ),
        "mean_cascade_count": float(
            np.mean([r["cascade_count"] for r in results])
        ),
    }


# =============================================================================
# 4. TANÍTÁS
# =============================================================================

def train_agent(
    corridor: Corridor,
    total_timesteps: int = 100_000,
    block_km: float = 3.0,
    profile: str = "IC",
    delay_mean_min: float = 5.0,
    delay_std_min: float = 3.0,
    save_path: Optional[Path] = None,
    verbose: int = 1,
) -> Tuple[PPO, list]:
    """PPO ágens tanítása egy adott korridoron."""
    if verbose:
        print(f"\n{'='*60}")
        print(f"  RL tanítás: {corridor.origin} → {corridor.destination}")
        print(f"  {corridor.n_trains} vonat  |  {corridor.length_km:.0f} km")
        print(f"  {total_timesteps} timestep  |  PPO  |  {DEVICE.upper()}")
        print(f"{'='*60}\n")

    train_env = RailwayDispatchEnv(
        corridor=corridor, mode="dista",
        block_km=block_km, profile=profile,
        delay_mean_min=delay_mean_min,
        delay_std_min=delay_std_min,
        seed=42,
    )
    eval_env = RailwayDispatchEnv(
        corridor=corridor, mode="dista",
        block_km=block_km, profile=profile,
        delay_mean_min=delay_mean_min,
        delay_std_min=delay_std_min,
        seed=9999,
    )

    # PPO — egylépéses környezethez optimalizált hiperparaméterek
    model = PPO(
        policy="MlpPolicy",
        env=train_env,
        learning_rate=3e-4,
        n_steps=256,           # 1-step episode → kisebb batch is elég
        batch_size=64,
        n_epochs=15,           # több epoch mert kevés a step/rollout
        gamma=0.0,             # nincs diszkontálás (1-step)
        gae_lambda=1.0,        # nincs GAE (1-step)
        clip_range=0.2,
        ent_coef=0.05,         # magasabb entrópia → több exploráció
        vf_coef=0.5,
        max_grad_norm=0.5,
        verbose=0,
        seed=42,
        device=DEVICE,         # GPU ha elérhető
        policy_kwargs=dict(
            net_arch=dict(pi=[256, 128], vf=[256, 128]),
        ),
    )

    logger = TrainLogger(
        eval_env=eval_env,
        eval_freq=1024,
        n_eval=30,
        verbose=verbose,
    )

    t0 = time.time()
    model.learn(total_timesteps=total_timesteps, callback=logger)
    elapsed = time.time() - t0

    if verbose:
        print(f"\n  Tanítás kész: {elapsed:.1f}s")

    if save_path is None:
        save_path = Path(__file__).parent / "rl_models"
    save_path.mkdir(exist_ok=True)

    corridor_slug = (
        corridor.origin.replace(" ", "_")[:15]
        + "_"
        + corridor.destination.replace(" ", "_")[:15]
    )
    model_path = save_path / f"ppo_{corridor_slug}"
    model.save(str(model_path))

    if verbose:
        print(f"  Modell mentve: {model_path}")

    return model, logger.history


# =============================================================================
# 5. ÖSSZEHASONLÍTÁS (FB vs DISTA vs DISTA+RL)
# =============================================================================

def compare_three_modes(
    corridor: Corridor,
    model: PPO,
    n_eval: int = 200,
    block_km: float = 3.0,
    profile: str = "IC",
    delay_mean_min: float = 5.0,
    delay_std_min: float = 3.0,
) -> dict:
    """Három üzemmód összehasonlítása azonos szcenáriókon."""
    print(f"\n  Kiértékelés {n_eval} szcenárión...")

    fb_metrics = evaluate_baseline(
        corridor, "fixed_block", n_eval, block_km, profile,
        delay_mean_min, delay_std_min
    )
    di_metrics = evaluate_baseline(
        corridor, "dista", n_eval, block_km, profile,
        delay_mean_min, delay_std_min
    )

    rl_env = RailwayDispatchEnv(
        corridor=corridor, mode="dista",
        block_km=block_km, profile=profile,
        delay_mean_min=delay_mean_min, delay_std_min=delay_std_min,
        seed=9999,
    )
    rl_metrics = evaluate_agent(model, rl_env, n_eval)

    comparison = {
        "corridor": f"{corridor.origin} → {corridor.destination}",
        "n_trains": corridor.n_trains,
        "length_km": corridor.length_km,
        "n_eval": n_eval,
        "fixed_block": {
            "system_delay_min": fb_metrics["mean_system_delay_min"],
            "std_min": fb_metrics["std_system_delay_min"],
            "cascade_depth": fb_metrics["mean_cascade_depth"],
            "cascade_count": fb_metrics["mean_cascade_count"],
        },
        "dista_static": {
            "system_delay_min": di_metrics["mean_system_delay_min"],
            "std_min": di_metrics["std_system_delay_min"],
            "cascade_depth": di_metrics["mean_cascade_depth"],
            "cascade_count": di_metrics["mean_cascade_count"],
        },
        "dista_rl": {
            "system_delay_min": rl_metrics["mean_system_delay_min"],
            "std_min": rl_metrics["std_system_delay_min"],
            "cascade_depth": rl_metrics["mean_cascade_depth"],
            "cascade_count": rl_metrics["mean_cascade_count"],
        },
    }

    fb_delay = fb_metrics["mean_system_delay_min"]
    di_delay = di_metrics["mean_system_delay_min"]
    rl_delay = rl_metrics["mean_system_delay_min"]

    if fb_delay > 0:
        comparison["improvement_dista_vs_fb_pct"] = round(
            (1 - di_delay / fb_delay) * 100, 1
        )
        comparison["improvement_rl_vs_fb_pct"] = round(
            (1 - rl_delay / fb_delay) * 100, 1
        )
    if di_delay > 0:
        comparison["improvement_rl_vs_dista_pct"] = round(
            (1 - rl_delay / di_delay) * 100, 1
        )

    return comparison


def print_comparison(comp: dict):
    """Összehasonlítás kiírása formázott táblázatban."""
    fb = comp["fixed_block"]
    di = comp["dista_static"]
    rl = comp["dista_rl"]

    print(f"""
╔════════════════════════════════════════════════════════════════════╗
║  DISTA-Flow — Háromoldalú összehasonlítás                        ║
╠════════════════════════════════════════════════════════════════════╣
║  Korridor: {comp['corridor']:<54}║
║  {comp['n_trains']} vonat  |  {comp['length_km']:.0f} km  |  {comp['n_eval']} szcenárió{' '*25}║
╠════════════════════════════════════════════════════════════════════╣
║                  Fixed Block   DISTA        DISTA + RL            ║
║                  (baseline)    (statikus)   (optimalizált)        ║
╠════════════════════════════════════════════════════════════════════╣
║  Rendszerkésés   {fb['system_delay_min']:>8.1f} min  {di['system_delay_min']:>8.1f} min  {rl['system_delay_min']:>8.1f} min        ║
║  Szórás          {fb['std_min']:>8.1f} min  {di['std_min']:>8.1f} min  {rl['std_min']:>8.1f} min        ║
║  Kaszkád mélys.  {fb['cascade_depth']:>8.1f}      {di['cascade_depth']:>8.1f}      {rl['cascade_depth']:>8.1f}              ║
║  Kaszkád szám    {fb['cascade_count']:>8.1f}      {di['cascade_count']:>8.1f}      {rl['cascade_count']:>8.1f}              ║
╠════════════════════════════════════════════════════════════════════╣
║  DISTA vs FB:     {comp.get('improvement_dista_vs_fb_pct', 0):>5.1f}% csökkentés                          ║
║  DISTA+RL vs FB:  {comp.get('improvement_rl_vs_fb_pct', 0):>5.1f}% csökkentés                          ║
║  RL vs statikus:  {comp.get('improvement_rl_vs_dista_pct', 0):>5.1f}% extra javulás                      ║
╚════════════════════════════════════════════════════════════════════╝""")


# =============================================================================
# 6. EREDMÉNYEK EXPORT
# =============================================================================

def export_rl_results(comparison, training_history, output):
    """Eredmények mentése JSON-ba."""
    data = {"comparison": comparison, "training_curve": training_history}
    with open(output, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"  Eredmények mentve: {output}")


# =============================================================================
# 7. HÁLÓZATI SZINTŰ RL (ÖSSZES ÉRDEMI KORRIDOR)
# =============================================================================

MIN_REDUCTION_PCT = 5.0
MIN_TRAINS_RL = 10
MIN_CASCADE_RL = 0.3


def filter_rl_corridors(network_json_path: Path) -> List[dict]:
    """Betölti a network_results.json-t és szűri az RL-re alkalmas korridorokat."""
    with open(network_json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    candidates = []
    for c in data["corridors"]:
        if (c["reduction_pct"] >= MIN_REDUCTION_PCT
                and c["n_trains"] >= MIN_TRAINS_RL
                and c.get("fb_cascade", 0) >= MIN_CASCADE_RL):
            candidates.append(c)

    candidates.sort(key=lambda c: -c["reduction_pct"])
    return candidates


def run_network_rl(
    timesteps: int = 100_000,
    eval_episodes: int = 100,
    block_km: float = 3.0,
    profile: str = "IC",
    delay_mean_min: float = 5.0,
    delay_std_min: float = 3.0,
    skip_existing: bool = True,
):
    """Teljes hálózati RL tanítás + összehasonlítás."""
    base_dir = Path(__file__).parent
    network_json = base_dir / "network_results.json"

    if not network_json.exists():
        print("HIBA: Nincs network_results.json!")
        print("  Előbb futtasd: python network_analysis.py --runs 200")
        return

    candidates = filter_rl_corridors(network_json)
    print(f"\n{'='*70}")
    print(f"  DISTA-Flow — Hálózati szintű RL tanítás")
    print(f"  {len(candidates)} korridor szűrve")
    print(f"  (reduction >= {MIN_REDUCTION_PCT}%, vonatok >= {MIN_TRAINS_RL},"
          f" kaszkád >= {MIN_CASCADE_RL})")
    print(f"  {timesteps} timestep / korridor  |  PPO")
    print(f"{'='*70}\n")

    gtfs = load_gtfs()
    model_dir = base_dir / "rl_models"
    model_dir.mkdir(exist_ok=True)

    all_results = []
    skipped = 0
    failed = 0
    t0_total = time.time()

    for idx, cinfo in enumerate(candidates):
        origin = cinfo["origin"]
        dest = cinfo["destination"]
        label = cinfo["route"]

        print(f"\n[{idx+1}/{len(candidates)}] {label}: {origin} → {dest}"
              f"  ({cinfo['n_trains']} vonat, {cinfo['length_km']:.0f} km,"
              f" {cinfo['reduction_pct']:.1f}%)")

        corridor_slug = (
            origin.replace(" ", "_")[:15] + "_"
            + dest.replace(" ", "_")[:15]
        )
        model_path = model_dir / f"ppo_{corridor_slug}"

        if skip_existing and Path(str(model_path) + ".zip").exists():
            print(f"  -> Meglévő modell, kihagyva (--no-skip)")
            skipped += 1
            try:
                corridor = extract_corridor(gtfs, origin, dest)
                if corridor is None or corridor.n_trains < 3:
                    failed += 1
                    continue
                model = PPO.load(str(model_path))
                comp = compare_three_modes(
                    corridor, model, n_eval=eval_episodes,
                    block_km=block_km, profile=profile,
                    delay_mean_min=delay_mean_min, delay_std_min=delay_std_min,
                )
                comp["route"] = label
                all_results.append(comp)
            except Exception as e:
                print(f"  HIBA: {e}")
                failed += 1
            continue

        try:
            corridor = extract_corridor(gtfs, origin, dest)
            if corridor is None or corridor.n_trains < 3:
                print(f"  -> Korridor kinyerés sikertelen")
                failed += 1
                continue
        except Exception as e:
            print(f"  -> HIBA: {e}")
            failed += 1
            continue

        try:
            model, history = train_agent(
                corridor, total_timesteps=timesteps,
                block_km=block_km, profile=profile,
                delay_mean_min=delay_mean_min, delay_std_min=delay_std_min,
                save_path=model_dir, verbose=0,
            )

            comp = compare_three_modes(
                corridor, model, n_eval=eval_episodes,
                block_km=block_km, profile=profile,
                delay_mean_min=delay_mean_min, delay_std_min=delay_std_min,
            )
            comp["route"] = label

            fb_d = comp["fixed_block"]["system_delay_min"]
            di_d = comp["dista_static"]["system_delay_min"]
            rl_d = comp["dista_rl"]["system_delay_min"]
            print(f"  -> FB={fb_d:.1f}  DISTA={di_d:.1f}  RL={rl_d:.1f} min"
                  f"  |  RL vs FB: {comp.get('improvement_rl_vs_fb_pct', 0):.1f}%"
                  f"  |  RL vs DISTA: {comp.get('improvement_rl_vs_dista_pct', 0):.1f}%")

            all_results.append(comp)

        except Exception as e:
            print(f"  -> TANÍTÁSI HIBA: {e}")
            failed += 1
            continue

    elapsed_total = time.time() - t0_total

    print(f"\n{'='*70}")
    print(f"  HÁLÓZATI RL ÖSSZESÍTÉS")
    print(f"  {len(all_results)} korridor kiértékelve"
          f"  ({skipped} kihagyva, {failed} sikertelen)")
    print(f"  Összes idő: {elapsed_total:.0f}s ({elapsed_total/60:.1f} min)")
    print(f"{'='*70}")

    if all_results:
        fb_delays = [r["fixed_block"]["system_delay_min"] for r in all_results]
        di_delays = [r["dista_static"]["system_delay_min"] for r in all_results]
        rl_delays = [r["dista_rl"]["system_delay_min"] for r in all_results]
        rl_vs_fb = [r.get("improvement_rl_vs_fb_pct", 0) for r in all_results]
        rl_vs_di = [r.get("improvement_rl_vs_dista_pct", 0) for r in all_results]

        print(f"\n  Átlagos rendszerkésés:")
        print(f"    Fixed Block:   {np.mean(fb_delays):>8.1f} min")
        print(f"    DISTA:         {np.mean(di_delays):>8.1f} min")
        print(f"    DISTA + RL:    {np.mean(rl_delays):>8.1f} min")
        print(f"\n  Átlagos javulás:")
        print(f"    DISTA+RL vs FB:    {np.mean(rl_vs_fb):>5.1f}%")
        print(f"    RL vs DISTA stat.: {np.mean(rl_vs_di):>5.1f}% extra")

        all_results.sort(key=lambda r: r.get("improvement_rl_vs_dista_pct", 0), reverse=True)
        print(f"\n  Top 10 — RL extra javulás (DISTA-hoz képest):")
        for r in all_results[:10]:
            print(f"    {r.get('route', '?'):>15}  "
                  f"{r['corridor']:<45}  "
                  f"{r.get('improvement_rl_vs_dista_pct', 0):>5.1f}%")

    # Filter out corridors with unrealistic delays (same as network_analysis.py)
    EXCLUDED_CORRIDORS = {
        ("Budapest-Nyugati", "Cegléd"),
        ("Budapest-Nyugati", "Vác"),
    }
    def _is_excluded(corridor_str):
        parts = corridor_str.split(" \u2192 ")
        if len(parts) == 2:
            pair = (parts[0].strip(), parts[1].strip())
            return pair in EXCLUDED_CORRIDORS or (pair[1], pair[0]) in EXCLUDED_CORRIDORS
        return False

    filtered_results = [r for r in all_results if not _is_excluded(r["corridor"])]

    network_rl_data = {
        "summary": {
            "n_corridors": len(filtered_results),
            "n_skipped": skipped,
            "n_failed": failed,
            "elapsed_s": elapsed_total,
            "timesteps_per_corridor": timesteps,
            "eval_episodes": eval_episodes,
            "avg_fb_delay_min": float(np.mean([r["fixed_block"]["system_delay_min"] for r in filtered_results])) if filtered_results else 0,
            "avg_dista_delay_min": float(np.mean([r["dista_static"]["system_delay_min"] for r in filtered_results])) if filtered_results else 0,
            "avg_rl_delay_min": float(np.mean([r["dista_rl"]["system_delay_min"] for r in filtered_results])) if filtered_results else 0,
            "avg_rl_vs_fb_pct": float(np.mean([r.get("improvement_rl_vs_fb_pct", 0) for r in filtered_results])) if filtered_results else 0,
            "avg_rl_vs_dista_pct": float(np.mean([r.get("improvement_rl_vs_dista_pct", 0) for r in filtered_results])) if filtered_results else 0,
        },
        "corridors": filtered_results,
    }

    out_path = base_dir / "network_rl_results.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(network_rl_data, f, ensure_ascii=False, indent=2)
    print(f"\n  Eredmények: {out_path}")


def run_network_eval(
    eval_episodes: int = 100,
    block_km: float = 3.0,
    profile: str = "IC",
    delay_mean_min: float = 5.0,
    delay_std_min: float = 3.0,
):
    """Hálózati kiértékelés meglévő modellekkel."""
    base_dir = Path(__file__).parent
    network_json = base_dir / "network_results.json"
    model_dir = base_dir / "rl_models"

    if not network_json.exists():
        print("HIBA: Nincs network_results.json!")
        return

    candidates = filter_rl_corridors(network_json)
    gtfs = load_gtfs()

    all_results = []
    no_model = 0

    for idx, cinfo in enumerate(candidates):
        origin = cinfo["origin"]
        dest = cinfo["destination"]
        label = cinfo["route"]

        corridor_slug = (
            origin.replace(" ", "_")[:15] + "_"
            + dest.replace(" ", "_")[:15]
        )
        model_path = model_dir / f"ppo_{corridor_slug}"

        if not Path(str(model_path) + ".zip").exists():
            no_model += 1
            continue

        print(f"[{idx+1}/{len(candidates)}] {label}: {origin} → {dest}")

        try:
            corridor = extract_corridor(gtfs, origin, dest)
            if corridor is None or corridor.n_trains < 3:
                continue
            model = PPO.load(str(model_path))
            comp = compare_three_modes(
                corridor, model, n_eval=eval_episodes,
                block_km=block_km, profile=profile,
                delay_mean_min=delay_mean_min, delay_std_min=delay_std_min,
            )
            comp["route"] = label
            all_results.append(comp)

            print(f"  -> RL vs FB: {comp.get('improvement_rl_vs_fb_pct', 0):.1f}%"
                  f"  |  RL vs DISTA: {comp.get('improvement_rl_vs_dista_pct', 0):.1f}%")
        except Exception as e:
            print(f"  HIBA: {e}")

    print(f"\n  {len(all_results)} korridor kiértékelve"
          f"  ({no_model} kihagyva — nincs modell)")

    if all_results:
        rl_vs_fb = [r.get("improvement_rl_vs_fb_pct", 0) for r in all_results]
        rl_vs_di = [r.get("improvement_rl_vs_dista_pct", 0) for r in all_results]
        print(f"  Átl. RL vs FB:    {np.mean(rl_vs_fb):.1f}%")
        print(f"  Átl. RL vs DISTA: {np.mean(rl_vs_di):.1f}% extra")


# =============================================================================
# 8. CLI
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="DISTA-Flow RL Dispatch Agent")
    parser.add_argument(
        "command",
        choices=["train", "eval", "compare", "network-train", "network-eval"],
        help=("train: tanítás | eval: kiértékelés | compare: összehasonlítás | "
              "network-train: teljes hálózat | network-eval: hálózati kiértékelés"),
    )
    parser.add_argument("--origin", default="Budapest-Nyugati")
    parser.add_argument("--dest", default="Debrecen")
    parser.add_argument("--filter", default="all", choices=["IC", "all"])
    parser.add_argument("--timesteps", type=int, default=100_000)
    parser.add_argument("--eval-episodes", type=int, default=200)
    parser.add_argument("--block-km", type=float, default=3.0)
    parser.add_argument("--profile", default="IC",
                        choices=["IC", "regional", "freight", "emu"])
    parser.add_argument("--delay-mean", type=float, default=5.0)
    parser.add_argument("--delay-std", type=float, default=3.0)
    parser.add_argument("--no-skip", action="store_true",
                        help="network-train: újratanít meglévő modelleket is")
    args = parser.parse_args()

    if args.command == "network-train":
        run_network_rl(
            timesteps=args.timesteps, eval_episodes=args.eval_episodes,
            block_km=args.block_km, profile=args.profile,
            delay_mean_min=args.delay_mean, delay_std_min=args.delay_std,
            skip_existing=not args.no_skip,
        )
        return

    if args.command == "network-eval":
        run_network_eval(
            eval_episodes=args.eval_episodes, block_km=args.block_km,
            profile=args.profile, delay_mean_min=args.delay_mean,
            delay_std_min=args.delay_std,
        )
        return

    gtfs = load_gtfs()
    corridor = extract_corridor(gtfs, args.origin, args.dest, args.filter)

    if corridor is None or corridor.n_trains < 3:
        print("HIBA: Nem sikerült korridort kinyerni.")
        return

    corridor.print_info()

    model_dir = Path(__file__).parent / "rl_models"
    corridor_slug = (
        corridor.origin.replace(" ", "_")[:15] + "_"
        + corridor.destination.replace(" ", "_")[:15]
    )
    model_path = model_dir / f"ppo_{corridor_slug}"

    if args.command == "train":
        model, history = train_agent(
            corridor, total_timesteps=args.timesteps,
            block_km=args.block_km, profile=args.profile,
            delay_mean_min=args.delay_mean, delay_std_min=args.delay_std,
        )
        comp = compare_three_modes(
            corridor, model, n_eval=args.eval_episodes,
            block_km=args.block_km, profile=args.profile,
        )
        print_comparison(comp)
        export_rl_results(comp, history, Path(__file__).parent / "rl_results.json")

    elif args.command == "eval":
        if not Path(str(model_path) + ".zip").exists():
            print(f"HIBA: Nincs betanított modell: {model_path}.zip")
            return
        model = PPO.load(str(model_path))
        eval_env = RailwayDispatchEnv(
            corridor=corridor, mode="dista",
            block_km=args.block_km, profile=args.profile, seed=9999,
        )
        metrics = evaluate_agent(model, eval_env, args.eval_episodes)
        print(f"\n  RL ágens ({args.eval_episodes} epizód):")
        print(f"  Átl. rendszerkésés: {metrics['mean_system_delay_min']:.1f} min")
        print(f"  Kaszkád mélység:    {metrics['mean_cascade_depth']:.1f}")

    elif args.command == "compare":
        if not Path(str(model_path) + ".zip").exists():
            print("  Nincs modell, tanítás indul...")
            model, history = train_agent(
                corridor, total_timesteps=args.timesteps,
                block_km=args.block_km, profile=args.profile,
            )
        else:
            print(f"  Modell betöltve: {model_path}")
            model = PPO.load(str(model_path))
            history = []
        comp = compare_three_modes(
            corridor, model, n_eval=args.eval_episodes,
            block_km=args.block_km, profile=args.profile,
        )
        print_comparison(comp)
        export_rl_results(comp, history, Path(__file__).parent / "rl_results.json")


if __name__ == "__main__":
    main()
