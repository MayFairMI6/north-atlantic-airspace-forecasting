import unittest
import numpy as np
from variable_velocity_baseline import predict, OBSERVED_TIMES, FUTURE_TIMES


class VariableVelocityTests(unittest.TestCase):
    def test_recovers_known_acceleration_and_units(self):
        v, a = np.array([2., -1.]), np.array([.03, .01])
        past = OBSERVED_TIMES[:, None] * v + .5 * OBSERVED_TIMES[:, None] ** 2 * a
        expected = FUTURE_TIMES[:, None] * v + .5 * FUTURE_TIMES[:, None] ** 2 * a
        np.testing.assert_allclose(predict(past, OBSERVED_TIMES, FUTURE_TIMES, 0), expected, atol=1e-10)

    def test_constant_speed_recovered(self):
        past = OBSERVED_TIMES[:, None] * np.array([3., 4.])
        expected = FUTURE_TIMES[:, None] * np.array([3., 4.])
        np.testing.assert_allclose(predict(past, OBSERVED_TIMES, FUTURE_TIMES, None), expected, atol=1e-10)

    def test_translation_and_future_observation_rejection(self):
        past = np.column_stack((OBSERVED_TIMES, OBSERVED_TIMES ** 2))
        offset = np.array([400., -200.])
        np.testing.assert_allclose(predict(past + offset, OBSERVED_TIMES, FUTURE_TIMES, 1),
                                   predict(past, OBSERVED_TIMES, FUTURE_TIMES, 1) + offset)
        with self.assertRaises(ValueError):
            predict(past, OBSERVED_TIMES + 5, FUTURE_TIMES, 0)


if __name__ == "__main__":
    unittest.main()
