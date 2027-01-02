import Foundation

@main
enum AyuGramPythonMetadataTests {
    static func main() throws {
        let preamble = "from base_plugin import BasePlugin\nSO_ARM64 = \"" + String(repeating: "A", count: 498_000) + "\"\n"
        let manifest = "__id__: str = 'voice_changer_rt'\n__name__ = \"Voice Changer RT\"\n__description__ = '''line 1\nline 2'''\n"
        let source = preamble + manifest + "class Plugin(BasePlugin):\n    pass\n"
        precondition(ayuGramLooksLikePythonPlugin(source))
        let fields = ayuGramPythonMetadata(source)
        precondition(fields["id"] == "voice_changer_rt")
        precondition(fields["name"] == "Voice Changer RT")
        precondition(fields["description"] == "line 1\nline 2")
        let alias = "\u{FEFF}__id__ = 'alias'\r\n__name__ = \"alias\"\r\n__sdk_version__ = '>=1.4.0'\r\nfrom hook_utils import find_class\r\n"
        precondition(ayuGramLooksLikePythonPlugin(alias))
        precondition(ayuGramPythonMetadata(alias)["id"] == "alias")
        precondition(!ayuGramLooksLikePythonPlugin("__name__='program'\nimport sys"))
        precondition(!ayuGramLooksLikePythonPlugin("from base_plugin import BasePlugin\n"))
        precondition(!ayuGramLooksLikePythonPlugin("print('not an extension')"))
        let hidden = "__id__ = \"hidden\"\n__name__ = \"Hidden\"\nimport base64, zlib\nexec(zlib.decompress(base64.b64decode(\"eJwDAAAAAAE=\")))\n"
        precondition(!ayuGramLooksLikePythonPlugin(hidden))
        precondition(ayuGramHasPythonPluginHeader(hidden))
        precondition(ayuGramPythonMetadata(hidden)["name"] == "Hidden")
        let packed = "import base64;__id__='one';__name__=\"One\";exec('')"
        precondition(ayuGramHasPythonPluginHeader(packed))
        precondition(ayuGramPythonMetadata(packed)["id"] == "one")
        precondition(ayuGramPythonMetadata(packed)["name"] == "One")
        precondition(!ayuGramHasPythonPluginHeader("__name__='program'\nimport sys"))
        precondition(!ayuGramHasPythonPluginHeader("print('__id__ = 1')"))
        precondition(!ayuGramHasPythonPluginHeader("__id__ = ''\n"))
        if CommandLine.arguments.count == 2 {
            let sample = try String(contentsOfFile: CommandLine.arguments[1], encoding: .utf8)
            precondition(ayuGramLooksLikePythonPlugin(sample))
            let metadata = ayuGramPythonMetadata(sample)
            precondition(metadata["id"] == "voice_changer_rt")
            precondition(metadata["name"] == "Voice Changer RT")
            precondition(metadata["version"] == "1.0.0")
        }
        print("Python metadata and classification passed")
    }
}
