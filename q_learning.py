#q-learning algorithm implemented by Ollama

import random
import grid as grid

ALPHA = 0.1
GAMMA = 0.9
EPSILON = 0.1
EPISODES = 2000
MAX_STEPS = 100

STATES = [
    (r, c)
    for r in range(grid.ROWS)
    for c in range(grid.COLS)
    if (r, c) not in grid.WALLS and (r, c) not in grid.TERMINALS
]
Q = {state: {action: 0.0 for action in grid.ACTION_NAMES} for state in STATES}


def choose_action(state):
    if random.random() < EPSILON:
        return random.choice(grid.ACTION_NAMES)
    return max(Q[state], key=Q[state].get)


def train():
    for _ in range(EPISODES):
        state = grid.START

        for _ in range(MAX_STEPS):
            action = choose_action(state)
            next_state, reward, done = grid.step(state, action)

            old_q = Q[state][action]
            if done:
                target = reward
            else:
                best_next_q = max(Q[next_state].values())
                target = reward + GAMMA * best_next_q

            Q[state][action] = old_q + ALPHA * (target - old_q)

            if done:
                break
            state = next_state


def show_policy():
    arrows = {"U": "^", "D": "v", "L": "<", "R": ">"}

    for r in range(grid.ROWS):
        row = []
        for c in range(grid.COLS):
            state = (r, c)
            if state == grid.START:
                row.append("S")
            elif state in grid.WALLS:
                row.append("X")
            elif state in grid.TERMINALS:
                row.append(str(int(grid.TERMINALS[state])))
            else:
                row.append(arrows[max(Q[state], key=Q[state].get)])
        print(" ".join(f"{cell:>2}" for cell in row))


def show_path():
    state = grid.START
    path = [state]
    seen = {state}

    for _ in range(MAX_STEPS):
        action = max(Q[state], key=Q[state].get)
        next_state, reward, done = grid.step(state, action)
        path.append(next_state)

        if done:
            print("Path:", path)
            print("Outcome: reached terminal", next_state, "with reward", reward)
            return

        if next_state in seen:
            print("Path:", path)
            print("Outcome: policy loop detected")
            return

        seen.add(next_state)
        state = next_state

    print("Path:", path)
    print("Outcome: maximum path length reached")


if __name__ == "__main__":
    train()
    print("Learned policy:")
    show_policy()
    print()
    show_path()