# Stemlight
A collection of huge fungi/nether tree farm related calculators and simulators combined under the alias 'Stemlight'.

## Mathematical & Algorithmic Foundations
The stochastic evaluation engines (`src/model/foliage_grid.py`, `src/model/batch_orders.py`) and exact Branch-and-Bound solver (`src/optimiser/bnb.py`) implement the exact $2^M$ Markov state recursions, Fréchet-clipped Kirkwood moment closure, Burnside symmetry canonicalisation, and Interval Bound Propagation proofs documented in the [Nether Silviculture working papers](https://github.com/ncolyer11/nether-silviculture).

## Instructions
To get started, simply download the latest .zip file containing the executable program in [Releases](https://github.com/ncolyer11/Stemlight/releases) or if you'd like to build it yourself then run the build.bat (or .sh for Linux) script after installing the required packages using `poetry install` or similiar.

## Features
Layout of some of the programs runnable with this:
![image](https://github.com/user-attachments/assets/77fab02a-6435-4328-b9fe-43b4b5f2834d)

![image](https://github.com/ncolyer11/Stemlight/assets/90807490/2277bc32-0f45-4e13-8f6d-13b68fc4a7b4)

- Stemlight currently runs on 21k lines of written code (25.4k in total, not counting translations or tests)
