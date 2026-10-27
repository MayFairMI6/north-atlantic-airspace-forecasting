"""Synthetic guard fixtures; passing tests do not establish real source independence."""
import copy
import unittest

from check_benchmark_splits import check_manifest


def source(sid, group, assignment):
    return dict(source_id=sid, source_group=group, content_identity=sid,
                assignment=assignment, group_verified=True,
                independence_evidence='synthetic test fixture', labels_frozen=True,
                policy_frozen=True, development_exposed=False, model_evaluated=False)


class SplitGuardTests(unittest.TestCase):
    def setUp(self):
        self.manifest = {'sources': [source('a', 'one', 'train'),
                                    source('b', 'two', 'validation'),
                                    source('c', 'three', 'test')]}

    def test_independent_fixture_ready(self):
        self.assertEqual(check_manifest(self.manifest, True), [])

    def test_shared_timeline_rejected(self):
        self.manifest['sources'][2]['source_group'] = 'one'
        self.assertTrue(check_manifest(self.manifest))

    def test_duplicate_content_rejected(self):
        self.manifest['sources'][2]['content_identity'] = 'a'
        self.assertTrue(check_manifest(self.manifest))

    def test_unresolved_provenance_rejected(self):
        self.manifest['sources'][2]['group_verified'] = False
        self.assertTrue(check_manifest(self.manifest))

    def test_development_overlap_rejected(self):
        self.manifest['sources'].append(source('d', 'three', 'development'))
        self.assertTrue(check_manifest(self.manifest))

    def test_external_freeze_required(self):
        ext = source('e', 'external', 'external_reserved')
        ext['labels_frozen'] = False
        self.manifest['sources'].append(ext)
        self.assertEqual(check_manifest(self.manifest), [])
        self.assertTrue(check_manifest(self.manifest, require_external_ready=True))
        ext['labels_frozen'] = True
        self.assertEqual(check_manifest(self.manifest, require_external_ready=True), [])
        ext['model_evaluated'] = True
        self.assertTrue(check_manifest(self.manifest))

    def test_planning_valid_but_not_core_ready(self):
        plan = copy.deepcopy(self.manifest)
        for row in plan['sources']:
            row.update(assignment='development', group_verified=False, labels_frozen=False)
        self.assertEqual(check_manifest(plan), [])
        self.assertTrue(check_manifest(plan, require_core_ready=True))


if __name__ == '__main__':
    unittest.main()
