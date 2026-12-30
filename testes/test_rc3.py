"""Regressões da atualização maior. Só lê os arquivos da construção."""
import json
from pathlib import Path
import sys
import unittest
from hashlib import sha256

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import msi
from pacote import ler


class Atualizacao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tree = json.loads((ROOT / "evidencias/imagem.json").read_text("utf8"))
        with msi.handle(msi.MSI.MsiOpenDatabaseW, str(msi.TARGET), None) as db:
            def tabela(nome, campos):
                sql = "SELECT " + ",".join("~" + col + "~" for col in campos.split()) + " FROM ~" + nome + "~"
                return list(ler(db, sql, len(campos.split())))
            cls.prop = dict(tabela("Property", "Property Value"))
            cls.pe = dict(tabela("File", "File Version"))
            cls.seq = dict(tabela("InstallExecuteSequence", "Action Sequence"))
            cls.limites = list(map(tuple, tabela("Upgrade", "VersionMin VersionMax ActionProperty")))
            cls.mesma_versao = dict(tabela("Upgrade", "ActionProperty Attributes"))
            cls.reg = dict(tabela("Registry", "Name Value"))

    def test_produto_e_familia(self):
        self.assertEqual(self.prop["UpgradeCode"], "{A1D3F647-5E5B-48D9-B3FD-C1D1BA17955B}")
        self.assertNotEqual(self.prop["ProductCode"], "{5653270D-4853-5569-AE72-69D154F70B59}")
        self.assertNotEqual(self.prop["ProductCode"], "{771CA6F2-AF31-5060-843F-BD32D9EA85D8}")
        self.assertEqual(self.prop["ProductCode"], self.reg["ProductCode"])
        self.assertEqual(self.prop["ProductVersion"], "7.0.1")
        self.assertEqual(self.reg["DisplayVersion"], self.prop["ProductVersion"])
        self.assertIn('VERSAO="7.0.1"', (msi.R/"app/central_windows.py").read_text("utf8"))

    def test_reposicao_apos_remocao(self):
        self.assertEqual(self.prop["REINSTALLMODE"], "amus")
        self.assertNotIn("REINSTALL", self.prop)
        ordem = [int(self.seq[a]) for a in ["CostFinalize", "InstallInitialize", "RemoveExistingProducts", "InstallFiles", "InstallFinalize"]]
        self.assertEqual(ordem, sorted(set(ordem)))
        self.assertIn(("", "7.0.1", "ANTERIOR"), self.limites)
        self.assertIn(("7.0.1", "", "MAISNOVA"), self.limites)

    def test_substitui_pacote_anterior_sem_imagemath(self):
        self.assertNotEqual(self.prop["ProductCode"], "{9F3FD365-1BD8-5844-BF50-2AB57C4051FF}")
        self.assertEqual(int(self.mesma_versao["ANTERIOR"]), 512)
        self.assertEqual(int(self.mesma_versao["MAISNOVA"]), 2)
        self.assertFalse(any("imagemath" in k.lower() or "_imagingmath" in k.lower() for k in self.tree))
        self.assertIn(r"runtime\packages\PIL\Image.py", self.tree)

    def test_runtime_somente_externo(self):
        from runtime import dll_vc, imports
        self.assertNotEqual(self.prop["ProductCode"], "{8B60A366-FDC1-5B84-87A6-3B065759D9A2}")
        self.assertFalse(any(dll_vc(Path(n).name) for n in self.tree))
        libs={n for n,_ in imports(msi.R / "runtime/packages/zxingcpp/zxingcpp.pyd")}
        self.assertIn("python3.dll", libs)
        self.assertTrue(all(n in {"python3.dll","kernel32.dll"} or n.startswith("api-ms-win-crt-") for n in libs))
        self.assertIn(r"licenses\juridico\Licencas_Terceiros\Bibliotecas\zxing-cpp-3.2.2\licenses\AVISOS.txt",self.tree)

    def test_versoes_reais(self):
        self.assertEqual(len(self.pe), 280)
        perfis = set()
        for i, p in enumerate(sorted(map(Path, self.tree)), 1):
            declarado = self.pe[f"F{i:05d}"]
            self.assertEqual(declarado, msi.versao_pe(msi.R / p), str(p))
            if declarado:
                perfis.add(str(p))
        self.assertEqual(len(perfis), 41)
        self.assertTrue({"EtiqLoja.exe", r"uninstall\Remover.exe", r"runtime\pythonw.exe"} <= perfis)

    def test_inventario_completo(self):
        arquivos = {str(p.relative_to(msi.R)): sha256(p.read_bytes()).hexdigest()
                    for p in msi.R.rglob("*") if p.is_file()}
        self.assertEqual(self.tree, arquivos)
        self.assertEqual(len([p for p in msi.R.iterdir() if p.is_dir()]), 7)
        self.assertEqual([p.name for p in msi.R.iterdir() if p.is_file()], ["EtiqLoja.exe"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
