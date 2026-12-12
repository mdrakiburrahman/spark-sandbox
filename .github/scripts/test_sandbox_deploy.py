import unittest
from unittest.mock import patch

import sandbox_deploy as deploy


class DeployTests(unittest.TestCase):
    def test_wrong_workspace_fails_before_deploy(self):
        with patch.dict("os.environ", UNIQUE_ENV_ID="mdrrahman"), \
                patch.object(deploy, "az_rest", return_value={"value": [{"id": "wrong"}]}), \
                self.assertRaisesRegex(SystemExit, "expected GUID"):
            deploy.preflight()

    def test_disablement_preserves_configuration_and_requires_live_readback(self):
        names = ("ad_hoc_etl", "demo_etl", "maintenance")
        items = [{"type": "DataPipeline", "displayName": name, "id": f"00000000-0000-0000-0000-00000000000{i}"} for i, name in enumerate(names)]
        active = {"id": items[0]["id"], "enabled": True, "configuration": {"type": "Cron", "interval": 180}, "executionData": {"parameter": 2}}
        with patch.object(deploy, "rows", side_effect=[[], [], [active], [active]]), \
                patch.object(deploy, "az_rest") as rest, self.assertRaisesRegex(SystemExit, "demo_etl still"):
            deploy.disable_schedules(items)
        rest.assert_called_once_with(f"{deploy.FABRIC}/items/{items[1]['id']}/jobs/Execute/schedules/{active['id']}",
                                     method="PATCH", body={"enabled": False, "configuration": active["configuration"], "executionData": active["executionData"]})
