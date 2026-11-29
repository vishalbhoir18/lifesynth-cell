"""Batched recurrent neural networks. Every organism has one.

The topology is fixed (inputs -> recurrent hidden layer -> outputs), so the whole
population can be evaluated with a few batched matrix multiplies. Evolution decides
*which* connections matter through the weights; a zero weight is a missing synapse.
The recurrent hidden layer gives organisms short-term memory. Combined with the
``clock`` input, that is enough for oscillators, wandering and rhythmic behaviour.

The brain is *sense -> think -> act*: the world fills ``x`` (see ``INPUTS``) every
tick and reads the ``OUTPUTS`` back as muscle and behaviour commands.
"""

from __future__ import annotations

import numpy as np

INPUT_INFO: dict[str, str] = {
    "bias": "Constant 1 (lets neurons have a resting level)",
    "energy": "Energy reserve as a fraction of capacity (homeostasis)",
    "health": "Tissue integrity (0 = dying)",
    "age": "Age as a fraction of the genetic lifespan",
    "maturity": "Developed cells / cells in the body plan",
    "light": "Light at the organism's position",
    "nutrient": "Dissolved nutrients at the organism's position",
    "pheromone": "Pheromone concentration (chemical communication)",
    "plant_near": "Proximity of the nearest algae (1 = touching, 0 = out of range)",
    "plant_sin": "Direction of the nearest algae (sine of relative angle)",
    "plant_cos": "Direction of the nearest algae (cosine of relative angle)",
    "meat_near": "Proximity of the nearest detritus/corpse",
    "meat_sin": "Direction of the nearest detritus (sine)",
    "meat_cos": "Direction of the nearest detritus (cosine)",
    "org_near": "Proximity of the nearest other organism",
    "org_sin": "Direction of the nearest organism (sine)",
    "org_cos": "Direction of the nearest organism (cosine)",
    "org_kin": "Genetic similarity to the nearest organism (kin recognition)",
    "org_size": "Relative size of the nearest organism (log ratio, squashed)",
    "org_diet": "Diet of the nearest organism (-1 herbivore ... +1 carnivore)",
    "light_grad_sin": "Direction of increasing light (phototaxis, sine)",
    "light_grad_cos": "Direction of increasing light (phototaxis, cosine)",
    "nutrient_grad_sin": "Direction of increasing nutrients (chemotaxis, sine)",
    "nutrient_grad_cos": "Direction of increasing nutrients (chemotaxis, cosine)",
    "pain": "Being bitten (decays over time)",
    "clock": "Internal oscillator (circadian-like, frequency is genetic)",
    "speed": "Forward speed",
}
OUTPUT_INFO: dict[str, str] = {
    "thrust": "Flagellar thrust forward (+) or backward (-)",
    "turn": "Turning torque (counter-clockwise +)",
    "attack": "Bite organisms touched by phagocytes when > 0",
    "mate": "Willingness to mate when > 0",
    "pheromone": "Pheromone secretion when > 0",
}

INPUTS = list(INPUT_INFO)
OUTPUTS = list(OUTPUT_INFO)
N_IN = len(INPUTS)
N_HID = 12
N_OUT = len(OUTPUTS)
IDX = {name: i for i, name in enumerate(INPUTS)}
OUT = {name: i for i, name in enumerate(OUTPUTS)}

_S_IH = N_HID * N_IN
_S_HH = N_HID * N_HID
_S_HO = N_OUT * N_HID
W_SIZE = _S_IH + _S_HH + N_HID + _S_HO + N_OUT
SEGMENTS = {  # name -> (offset, size); used by recombination and the UI
    "w_ih": (0, _S_IH),
    "w_hh": (_S_IH, _S_HH),
    "b_h": (_S_IH + _S_HH, N_HID),
    "w_ho": (_S_IH + _S_HH + N_HID, _S_HO),
    "b_o": (_S_IH + _S_HH + N_HID + _S_HO, N_OUT),
}


def unpack(brain: np.ndarray):
    """Split flat weight rows (n, W_SIZE) into matrices (views, not copies)."""
    n = brain.shape[0]
    o = 0
    w_ih = brain[:, o : o + _S_IH].reshape(n, N_HID, N_IN)
    o += _S_IH
    w_hh = brain[:, o : o + _S_HH].reshape(n, N_HID, N_HID)
    o += _S_HH
    b_h = brain[:, o : o + N_HID]
    o += N_HID
    w_ho = brain[:, o : o + _S_HO].reshape(n, N_OUT, N_HID)
    o += _S_HO
    b_o = brain[:, o : o + N_OUT]
    return w_ih, w_hh, b_h, w_ho, b_o


def forward(brain: np.ndarray, x: np.ndarray, h_prev: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """One synchronous update of every brain. Returns (hidden, outputs), both float32."""
    if brain.shape[0] == 0:
        return np.zeros((0, N_HID), np.float32), np.zeros((0, N_OUT), np.float32)
    w_ih, w_hh, b_h, w_ho, b_o = unpack(brain)
    pre = np.matmul(w_ih, x[:, :, None])[:, :, 0] + np.matmul(w_hh, h_prev[:, :, None])[:, :, 0] + b_h
    h = np.tanh(pre)
    out = np.tanh(np.matmul(w_ho, h[:, :, None])[:, :, 0] + b_o)
    return h.astype(np.float32), out.astype(np.float32)


def random_brains(rng: np.random.Generator, n: int, scale: float = 0.35, density: float = 0.3) -> np.ndarray:
    """Sparse random networks (most synapses absent)."""
    w = rng.normal(0.0, scale, (n, W_SIZE)) * (rng.random((n, W_SIZE)) < density)
    return w.astype(np.float32)


class BrainBuilder:
    """Hand-wire a brain, used for the ancestral (LUCA) and archetype genomes.

    >>> b = BrainBuilder()
    >>> b.sense("plant_sin", 0, 2.0).act(0, "turn", 2.0)   # steer towards algae
    """

    def __init__(self) -> None:
        self.w = np.zeros((1, W_SIZE), np.float32)
        self.w_ih, self.w_hh, self.b_h, self.w_ho, self.b_o = unpack(self.w)

    def sense(self, inp: str, hid: int, weight: float) -> BrainBuilder:
        self.w_ih[0, hid, IDX[inp]] += weight
        return self

    def recur(self, src: int, dst: int, weight: float) -> BrainBuilder:
        self.w_hh[0, dst, src] += weight
        return self

    def hidden_bias(self, hid: int, bias: float) -> BrainBuilder:
        self.b_h[0, hid] += bias
        return self

    def act(self, hid: int, out: str, weight: float) -> BrainBuilder:
        self.w_ho[0, OUT[out], hid] += weight
        return self

    def out_bias(self, out: str, bias: float) -> BrainBuilder:
        self.b_o[0, OUT[out]] += bias
        return self

    def build(self) -> np.ndarray:
        return self.w[0].copy()


def describe() -> dict:
    return {
        "inputs": [{"name": k, "desc": v} for k, v in INPUT_INFO.items()],
        "outputs": [{"name": k, "desc": v} for k, v in OUTPUT_INFO.items()],
        "hidden": N_HID,
        "weights": W_SIZE,
    }
