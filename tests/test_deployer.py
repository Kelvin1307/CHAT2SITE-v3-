import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import deployer


class NetlifySiteCreationTests(unittest.TestCase):
    def test_deploy_waits_until_ready_and_checks_live_site_before_returning(self):
        order = []
        with tempfile.TemporaryDirectory() as output_dir:
            Path(output_dir, "index.html").write_text("<html>ready</html>", encoding="utf-8")
            deploy_response = Mock()
            deploy_response.json.return_value = {"id": "deploy-id", "required": []}

            with (
                patch.object(
                    deployer, "_create_site",
                    return_value={"id": "site-id", "url": "https://named.netlify.app"},
                ),
                patch.object(deployer, "_headers", return_value={}),
                patch.object(deployer.requests, "post", return_value=deploy_response),
                patch.object(
                    deployer, "_wait_for_deploy",
                    side_effect=lambda deploy_id: order.append(("ready", deploy_id)),
                ),
                patch.object(
                    deployer, "_verify_live_site",
                    side_effect=lambda site_url: order.append(("check", site_url)),
                ),
            ):
                result = deployer.deploy_site(output_dir, business_name="Named Site")

        self.assertEqual(result, ("https://named.netlify.app", "site-id"))
        self.assertEqual(order, [
            ("ready", "deploy-id"),
            ("check", "https://named.netlify.app"),
        ])

    def test_wait_for_deploy_rejects_netlify_error_state(self):
        response = Mock()
        response.json.return_value = {"state": "error"}
        with patch.object(deployer, "_headers", return_value={}), patch.object(
            deployer.requests, "get", return_value=response
        ):
            with self.assertRaisesRegex(RuntimeError, "deployment failed"):
                deployer._wait_for_deploy("deploy-id")

    def test_live_site_check_rejects_empty_response(self):
        response = Mock(content=b"")
        with patch.object(deployer.requests, "get", return_value=response):
            with self.assertRaisesRegex(RuntimeError, "empty website"):
                deployer._verify_live_site("https://named.netlify.app")

    def test_site_collection_uses_only_renderer_output_root_files(self):
        with tempfile.TemporaryDirectory() as output_dir:
            base = Path(output_dir)
            (base / "index.html").write_text("<html></html>", encoding="utf-8")
            (base / "styles.css").write_text("body {}", encoding="utf-8")
            old_build = base / "old-build-id"
            old_build.mkdir()
            (old_build / "index.html").write_text("stale site", encoding="utf-8")

            collected_base, files = deployer._collect_site_files(output_dir)

        self.assertEqual(collected_base, base)
        self.assertEqual(set(files), {"/index.html", "/styles.css"})

    def test_long_business_name_is_truncated_to_netlify_site_name_limit(self):
        response = Mock()
        response.json.return_value = {"id": "site-id"}

        with patch.object(deployer, "_headers", return_value={}), patch.object(
            deployer.requests, "post", return_value=response
        ) as post:
            result = deployer._create_site("A" * 100)

        site_name = post.call_args.kwargs["json"]["name"]
        self.assertEqual(result, {"id": "site-id"})
        self.assertLessEqual(len(site_name), deployer.NETLIFY_SITE_NAME_MAX_LENGTH)
        self.assertRegex(site_name, r"^[a-z0-9-]+-[a-f0-9]{8}$")

    def test_name_conflict_retries_with_a_fresh_suffix(self):
        conflict = Mock(status_code=422, text='{"errors":{"subdomain":["must be unique"]}}')
        conflict.raise_for_status.side_effect = deployer.requests.HTTPError("422 conflict")
        success = Mock(status_code=201, text="")
        success.json.return_value = {"id": "site-id"}

        with patch.object(deployer, "_headers", return_value={}), patch.object(
            deployer.requests, "post", side_effect=[conflict, success]
        ) as post, patch.object(
            deployer.secrets, "token_hex", side_effect=["deadbeef", "cafebabe"]
        ):
            result = deployer._create_site("Sample Business")

        names = [call.kwargs["json"]["name"] for call in post.call_args_list]
        self.assertEqual(result, {"id": "site-id"})
        self.assertEqual(names, ["sample-business-deadbeef", "sample-business-cafebabe"])


if __name__ == "__main__":
    unittest.main()
