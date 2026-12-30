from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lint_shadow import ScopedSnapshot
from tavall_lint.rules_jvm_features import reloadable, transport


class FeatureChecks(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.java = Path("chat/src/main/java/org/tavall/Send.java")
        self.put(self.java, 'class Send { String hint = "new Socket()"; /* HttpClient.newBuilder() */ }')
        self.put("chat/README.md", "| Module Type | `FEATURE` |")
        self.manifest = Path("chat/.tavallcd/module.yaml")
        self.valid = """type: FEATURE
moduleId: chat
entrypoint: org.tavall.Chat
reloadPolicy:
  hotReloadable: true
  cleanupPreviousGeneration: true
  isolationMode: CLASSLOADER_ISOLATED
  drainTimeoutSeconds: 30
  lifecycleHooks: [load, start, activate, quiesce, drain, close]
"""
        self.put(self.manifest, self.valid)

    def put(self, path, text):
        dest = self.root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text)

    def scope(self):
        return ScopedSnapshot(self.root, [self.java])

    def test_changed_java_checks_unchanged_owner(self):
        self.assertEqual("PASS", reloadable(self.scope())[0])
        self.assertEqual("PASS", transport(self.scope())[0])
        for original, replacement in [("30", "0"), ("true", "false"), ("chat", "other"),
                                      ("CLASSLOADER_ISOLATED", "SHARED"), ("drain, close", "close, drain")]:
            with self.subTest(original=original):
                self.put(self.manifest, self.valid.replace(original, replacement))
                self.assertEqual("FINDINGS", reloadable(self.scope())[0])

    def test_invalid_missing_and_deleted_manifest(self):
        self.put(self.manifest, "type: [")
        self.assertEqual("INCOMPLETE", reloadable(self.scope())[0])
        (self.root / self.manifest).unlink()
        snap = ScopedSnapshot(self.root, [])
        snap.output_changes = (self.manifest,)
        self.assertEqual("FINDINGS", reloadable(snap)[0])

    def test_transport_creation_and_typed_call(self):
        for call in ["new java.net.Socket()", "HttpClient.newBuilder()", "SocketChannel.open()",
                     "ManagedChannelBuilder.forAddress(host, port)", "new ServerSocket(port)"]:
            self.put(self.java, "class Send { Object conn = " + call + "; }")
            self.assertEqual("FINDINGS", transport(self.scope())[0], call)
        self.put(self.java, "class Send { void send() { route.send(request); } }")
        self.assertEqual("PASS", transport(self.scope())[0])

    def test_provider_and_tests_are_separate(self):
        provider = Path("network/src/main/java/Provider.java")
        test = Path("chat/src/test/java/Fixture.java")
        for path in (provider, test):
            self.put(path, "class Example { Object conn = new Socket(); }")
        self.assertEqual("NOT_APPLICABLE", transport(ScopedSnapshot(self.root, [provider, test]))[0])
