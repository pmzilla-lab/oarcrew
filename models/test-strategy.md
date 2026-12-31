# Test strategy

This is a model: adapt it to your project, whose test strategy it becomes.

## 1. What the tests protect

The tests protect what a user of the project can see or lose: its behaviour, its data and the refusals that guard them. A change of behaviour starts with a test that fails for the right reason. A test is never weakened, skipped or deleted to make a run pass.

## 2. Test levels

**Pyramide par feature**: unit tests the majority, then integration, then end to end on the main journey only.

- Unit: one rule or function, no network and no database.
- Integration: two real parts together, on throwaway data.
- End to end: the main journey of a user, and no other.

## 3. What is never tested on real data

No test reads or writes real data, a real tracker or a real database, and none holds a secret. Tests use synthetic data written for them.
