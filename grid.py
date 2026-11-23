import random

#This file is taken from 440strategy q_learning_grid.py

# ---------------- Environment ----------------
ROWS, COLS = 4, 4
START = (0, 0)
WALLS = {(1, 1)}                          # 'X': blocked, bumping keeps you in place
TERMINALS = {(3, 1): -1.0, (3, 3): 10.0}  # terminal cells and their rewards
LIVING_REWARD = -0.04                         # reward for ordinary moves ('.' cells)

ACTIONS = {"U": (-1, 0), "D": (1, 0), "L": (0, -1), "R": (0, 1)}
ACTION_NAMES = list(ACTIONS)


def step(state, action):
    """Apply an action; return (next_state, reward, done)."""
    dr, dc = ACTIONS[action]
    r, c = state[0] + dr, state[1] + dc
    if not (0 <= r < ROWS and 0 <= c < COLS) or (r, c) in WALLS:
        r, c = state  # off-grid or wall: stay put
    nxt = (r, c)
    if nxt in TERMINALS:
        return nxt, TERMINALS[nxt], True
    return nxt, LIVING_REWARD, False