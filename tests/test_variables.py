import unittest

from app.bootstrap import prepare
prepare()

from test_condition import ConditionRunTests, css, when
from test_feedback import StudioCase
from test_flow import FlowPageTests, note, step
from app.projects.project import new_step, read_json
from automation.errors import AutomationError
from automation.flow import offered, strangers
from automation.steps import OTHERWISE
from automation.values import calculate, make, part


def read(target, name, action="object.read_text", **params):
    return {**new_step(action, css(target), params), "store": name}


def made(action, name, **params):
    return {**new_step(action, params=params), "store": name}


class ValueTests(unittest.TestCase):
    def test_a_part_of_the_text_is_taken(self):
        text = "Sipariş No: AB-12\nToplam: 1.249,50 TL"
        self.assertEqual([part("Toplam: 1.249,50 TL"), part(text, "after", "toplam:"), part(text, "before", "\n"), part(text, "between", "No: ", "\n"),
                          part(text, "word", index=3), part(text, "word", index=-1), part(text, "line", index=2)],
                         [1249.5, "1.249,50 TL", "Sipariş No: AB-12", "AB-12", "AB-12", "TL", "Toplam: 1.249,50 TL"])
        for wrong in (lambda: part("yok"), lambda: part(text, "after", "KDV"), lambda: part(text, "word", index=99)):
            with self.assertRaises(AutomationError):
                wrong()

    def test_numbers_are_calculated_and_values_are_made(self):
        self.assertEqual([calculate("1.249,50 TL", "multiply", "2"), calculate(0.1, "add", 0.2), calculate("10", "divide", "4"), calculate("5", "subtract", "7")], [2499, 0.3, 2.5, -2])
        with self.assertRaises(ValueError):
            calculate(1, "divide", 0)
        self.assertEqual((len(make("number", 9)), len(make("text", 4)), make("email").count("@"), len(make("date")), make("date", form="cizgi")[4]), (9, 4, 1, 10, "-"))
        self.assertNotEqual(make("text", 20), make("text", 20))


class VariableRunTests(ConditionRunTests):
    test_every_action_can_decide = test_python_code_decides_the_same = test_a_mistake_is_not_a_missed_condition = None

    def test_a_name_read_from_the_page_is_written_elsewhere(self):
        steps = [step(0, "web.open"), step(0, "web.navigate", url=self.url),
                 read("#ad", "ad_soyad"), made("data.part", "ad", text="${ad_soyad}", how="word", index=1),
                 new_step("object.write", css("#kutu"), {"value": "Merhaba ${ad}"}), new_step("assert.value", css("#kutu"), {"expected": "Merhaba Ayşe"}),
                 read("#kutu", "yazilan", "object.read_value"), step(0, "assert.equal", expected="Merhaba Ayşe", actual="${yazilan}"),
                 read("#toplam", "toplam"), made("data.part", "tutar", text="${toplam}"), made("data.calculate", "iki", left="${tutar}", sign="multiply", right="2"),
                 step(0, "flow.if_value", left="${iki}", compare="greater", right="2000"), note(1, "pahalı ${iki}"), step(0, OTHERWISE), note(1, "ucuz"),
                 when(0, "assert.text_contains", "#ad", expected="${ad}"), note(1, "aynı kişi"),
                 made("data.make", "eposta", kind="email"), new_step("object.write", css("#kutu"), {"value": "${eposta}"}), new_step("assert.value_contains", css("#kutu"), {"expected": "@example.com"})]
        result = self.run_steps(steps)
        self.assertEqual(result["status"], "PASS", result["message"])
        self.assertEqual(self.logs, ["pahalı 2499", "aynı kişi"])
        self.assertEqual(strangers(self.project, steps), {})


    def test_steps_ask_whether_a_variable_exists(self):
        asks = lambda name, present=True: step(0, "flow.if_variable", variable=name, present=present)
        steps = [step(0, "flow.if_value", left="1", compare="equal", right="1"), step(1, "runtime.set", name="kupon", value="X1"),
                 asks("kupon"), note(1, "kupon ${kupon}"), step(0, OTHERWISE), note(1, "kupon yok"),
                 asks("indirim"), note(1, "indirim ${indirim}"), step(0, OTHERWISE), note(1, "indirim yok"),
                 asks("indirim", False), note(1, "yine yok"), step(0, OTHERWISE), note(1, "var ${indirim}")]
        result = self.run_steps(steps)
        self.assertEqual((result["status"], self.logs), ("PASS", ["kupon X1", "indirim yok", "yine yok"]), result["message"])
        self.assertEqual(strangers(self.project, steps), {})
        self.assertEqual(strangers(self.project, [*steps[:10], note(0, "${indirim}")]), {10: "indirim"})

    def test_a_password_stays_hidden(self):
        result = self.run_steps([step(0, "web.open"), step(0, "web.navigate", url=self.url), read("#ad", "sifre"), note(0, "gelen ${sifre}")])
        self.assertEqual((result["status"], result["steps"][2]["actual"], self.logs), ("PASS", "***", ["gelen ***"]))

    def test_a_check_keeps_only_what_it_found(self):
        check = {**step(0, "assert.equal", expected="a", actual="a"), "store": "sonuc"}
        self.run_steps([check, note(0, "${sonuc} ${sonuc.passed} ${sonuc.expected}")])
        self.assertEqual(self.logs, ["a True a"])


class VariablePageTests(StudioCase):
    opened = FlowPageTests.opened

    def test_a_name_kept_for_reading_goes_away_with_the_reading(self):
        editor = self.opened(new_step("web.open", params={"browser": "chrome"}), new_step(""))
        grid, panel = editor.steps.grid, editor.panel
        grid.selectRow(1)
        panel.choose("ekrandaki_yaziyi_oku")
        panel.store.setText("lang")
        self.assertTrue(panel.save())
        self.assertEqual(editor.steps.steps[1]["store"], "lang")
        panel.choose("bekle")
        self.assertTrue(panel.store_box.isHidden())
        self.assertTrue(panel.save())
        self.assertNotIn("store", editor.steps.steps[1])

    def test_a_name_left_on_an_old_step_can_be_cleared(self):
        editor = self.opened(new_step("web.open", params={"browser": "chrome"}), {**new_step("runtime.wait", params={"seconds": 1}), "store": "lang"})
        panel = editor.panel
        editor.steps.grid.selectRow(1)
        self.assertFalse(panel.store_box.isHidden())
        self.assertEqual(panel.store.text(), "lang")
        panel.store.clear()
        panel.commit()
        self.assertTrue(panel.save())
        self.assertNotIn("store", editor.steps.steps[1])

    def test_reading_asks_for_a_name_and_offers_it_later(self):
        editor = self.opened(new_step("web.open", params={"browser": "chrome"}), new_step(""), new_step("runtime.log", params={"message": "x"}))
        steps, grid, panel = editor.steps, editor.steps.grid, editor.panel
        grid.selectRow(1)
        panel.choose("ekrandaki_yaziyi_oku")
        self.assertEqual(panel.store.text(), "ekran_yazisi")
        self.assertIn("${ekran_yazisi}", panel.usage.text())
        panel.store.setText("kullanıcı adı")
        panel.commit()
        self.assertTrue(panel.save())
        self.assertEqual(steps.steps[1]["store"], "kullanıcı_adı")
        self.assertEqual(offered(self.project, steps.steps, 2)[0], ("kullanıcı_adı", "${kullanıcı_adı}"))
        grid.selectRow(2)
        field = panel.form.fields["mesaj"]
        field.editor.clear()
        field.insert("${kullanıcı_adı}")
        self.assertTrue(panel.save())
        self.assertEqual(steps.strange, {})
        steps.delete([1])
        self.assertEqual(list(steps.strange.values()), ["kullanıcı_adı"])
        self.assertIn("kullanıcı_adı", steps.lack_note(steps.steps[1])[0][0])

    def test_a_variable_is_named_without_marks(self):
        editor = self.opened(new_step("runtime.set", params={"name": "fiyat", "value": "5"}), new_step(""))
        editor.steps.grid.selectRow(1)
        editor.panel.choose("degisken_varsa")
        editor.panel.form.fields["degisken"].insert("${fiyat}")
        self.assertTrue(editor.panel.save())
        self.assertEqual(editor.steps.steps[1]["params"], {"variable": "fiyat", "present": True})
        self.assertIn("fiyat", editor.steps.grid.item(1, 3).text())

    def test_the_menu_leads_to_a_reading_step(self):
        editor = self.opened(new_step("runtime.log", params={"message": "x"}))
        editor.steps.grid.selectRow(0)
        editor.panel.form.fields["mesaj"].reading.emit()
        self.assertEqual((len(editor.steps.steps), editor.steps.grid.currentRow(), editor.panel.operation.name), (2, 0, "metni_oku"))

    def test_values_set_in_shared_steps_and_files_are_known(self):
        relative = self.project.create_case("Giriş", folder="shared_steps")
        data = read_json(self.project.path(relative))
        self.project.save(relative, {**data, "steps": [step(0, "runtime.set", name="oturum", value="1")]})
        self.project.save("variables/global.json", {"site": "a"})
        suite = self.project.create_suite("Set")
        self.project.save(suite, {**read_json(self.project.path(suite)), "variables": {"setten": "1"}})
        steps = [step(0, "flow.shared", shared=data["case_id"]), note(0, "${oturum} ${site} ${setten} ${env:YOL}"), note(0, "${yok.x}")]
        self.assertEqual(strangers(self.project, steps), {2: "yok.x"})
        self.assertEqual([name for name, _ in offered(self.project, steps, 1)], ["oturum", "setten", "site"])


del ConditionRunTests, FlowPageTests


if __name__ == "__main__":
    unittest.main()
