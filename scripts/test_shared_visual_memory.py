"""Causality, capacity, target isolation and mask invariants for the shared interface."""
import copy
import unittest

import numpy as np

from shared_visual_memory import build_manifest, forecast_features, qa_input, validate_input


class SharedMemoryTests(unittest.TestCase):
    def fixture(self):
        clip = dict(name="fixture", split="train", source_group="source",
                    frames=[dict(seconds=float(i), source_frame=i, file=f"{i}.png", sha256=str(i))
                            for i in range(12)])
        labels = {"fixture": dict(points=[[i * 2., i * 3.] for i in range(12)])}
        features = {"fixture": np.random.default_rng(4).normal(size=(12, 512)).astype(np.float32)}
        return [clip], labels, features

    def test_equal_budget_and_current_access(self):
        rows, _, _ = build_manifest(*self.fixture())
        current = rows[0]["current"]
        for row in rows[:7]:
            self.assertEqual(row["current"], current)
            self.assertEqual(len(row["history"]), row["budget"])
            self.assertEqual(len({v["frame_id"] for v in row["history"]}), row["budget"])

    def test_future_changes_do_not_change_inputs(self):
        clips, labels, features = self.fixture()
        altered_labels, altered_features = copy.deepcopy(labels), copy.deepcopy(features)
        altered_labels["fixture"]["points"][8:] = [[999., 999.]] * 4
        altered_features["fixture"][8:] += 1000
        rows, targets, _ = build_manifest(clips, labels, features)
        other, changed_targets, _ = build_manifest(clips, altered_labels, altered_features)
        self.assertEqual(rows[:7], other[:7])
        self.assertNotEqual(targets[0]["truth"], changed_targets[0]["truth"])
        for row in rows[:7]:
            for a, b in zip(forecast_features(row, features), forecast_features(row, altered_features)):
                np.testing.assert_array_equal(a, b)

    def test_masks_and_cv(self):
        clips, labels, features = self.fixture()
        rows, targets, _ = build_manifest(clips, labels, features)
        np.testing.assert_allclose(targets[0]["residual"], 0)
        for row in rows[:7]:
            f, times, mask = forecast_features(row, features)
            self.assertEqual(f.shape, (6, 512))
            self.assertEqual(mask.sum(), row["budget"] + 2)
            self.assertTrue(np.all(f[mask == 0] == 0))
            self.assertTrue(np.all(times[mask == 0] == 0))
            self.assertTrue(np.all(forecast_features(row, features, track_only=True)[2] == 0))

    def test_qa_never_receives_targets_or_hidden_frames(self):
        rows, _, queue = build_manifest(*self.fixture())
        annotation = dict(queue[0], human_approved=True, question="Which event happened first?",
                          acceptable_answers=["reference must not enter prompt"])
        for row in rows[:7]:
            inp = qa_input(row, annotation)
            ids = [v["frame_id"] for v in inp["frames"]]
            self.assertEqual(ids, [v["frame_id"] for v in row["history"] + row["current"]])
            changed = dict(annotation, acceptable_answers=["entirely different reference"])
            self.assertEqual(inp, qa_input(row, changed))
            self.assertNotIn("acceptable_answers", inp)
        with self.assertRaises(ValueError):
            qa_input(rows[0], queue[0])

    def test_future_frame_rejected(self):
        rows, _, _ = build_manifest(*self.fixture())
        row = copy.deepcopy(rows[0])
        row["current"][-1]["seconds"] = row["query_time"] + 1
        with self.assertRaises(ValueError):
            validate_input(row)

    def test_network_ignores_masked_feature_values(self):
        try:
            import torch
        except ImportError:
            self.skipTest("PyTorch is checked on GAIVI, not installed in this local data environment")
        from shared_budget_forecast import make_network
        torch.manual_seed(17)
        net = make_network().eval()
        data = dict(features=torch.zeros(1, 6, 512), times=torch.zeros(1, 6),
                    mask=torch.zeros(1, 6), numeric=torch.zeros(1, 4))
        x, t = torch.zeros(1, 6), torch.zeros(1, 1)
        baseline = net(x, data, t).detach()
        data["features"] += 999
        data["times"] += 999
        torch.testing.assert_close(baseline, net(x, data, t))


if __name__ == "__main__":
    unittest.main()
