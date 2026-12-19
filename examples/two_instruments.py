"""Two market makers share cash, pending-order reservations and execution."""

from mmrl.simulation import Config, Simulation

config = Config(seed=42, steps=1000, symbols=("A", "B"), coordinated=True)
result = Simulation(config).run()
print(result.metrics)
