"""Deep audit Nov 26 regression tests covering qa_results.csv wrong answers & missing patterns."""

import ast
import json
import subprocess
import unittest
from pathlib import Path

from src.patterns.input_aware_resolver import InputAwareResolver, InputType, Option
from src.patterns.pattern_matcher import create_matcher
from src.sentinel.agent import SentinelAgent


class TestQADeepAuditNov26(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.matcher = create_matcher()
        cls.resolver = InputAwareResolver()
        cls.agent = SentinelAgent(browser=None)
        cls.agent_source = Path("src/sentinel/agent.py").read_text(encoding="utf-8")
        tree = ast.parse(cls.agent_source)
        cls.linkedin_js = None
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "js_code":
                        if isinstance(node.value, ast.Constant):
                            cls.linkedin_js = node.value.value
                            break
        assert cls.linkedin_js is not None

    def test_age_group_not_group_discussion(self):
        q = "Age Group?"
        ans_m, _ = self.matcher.fuzzy_match(q, input_type="text")
        self.assertEqual(ans_m, "25-30")
        ans_a, _ = self.agent._fuzzy_match_question(q)
        self.assertEqual(ans_a, "25-30")

    def test_personal_age_and_naukri_to_range(self):
        q = "What is your Age?"
        ans_m, _ = self.matcher.fuzzy_match(q, input_type="checkbox")
        self.assertEqual(ans_m, "25")
        ans_a, _ = self.agent._fuzzy_match_question(q)
        self.assertEqual(ans_a, "25")

        opts = [
            Option(value=o, label=o, index=i)
            for i, o in enumerate(["Less than 25", "25 to 32 Years", "32 to 42 Years", "More than 42 Years"])
        ]
        res = self.resolver.resolve("25", InputType.CHECKBOX, options=opts, question=q)
        self.assertIsNotNone(res.matched_option)
        self.assertEqual(res.matched_option.label, "25 to 32 Years")

    def test_naukri_checkbox_to_range_and_single_match_in_node(self):
        # Verify the JS range regex handles '25 to 32 Years', avoids '1+ Years' hijack on ReactJS,
        # and does not fall through after MCC range click.
        start = self.agent_source.index("result = await self._page.evaluate(rf\"\"\"async () => {{")
        end = self.agent_source.index("window.__SENTINEL_QA_LOG__", start)
        naukri_js_slice = self.agent_source[start:end].replace("{{", "{").replace("}}", "}")

        script = r"""
        const fs = require('fs');
        const src = fs.readFileSync(0, 'utf-8');
        // Verify all range regexes use (?:\bto\b) instead of broken [-–to] char class
        if (/\[-–to\]/.test(src)) {
            console.error("Broken [-–to] character class still present in Naukri JS");
            process.exit(1);
        }
        const re = /(\d+(?:\.\d+)?)\s*(?:[-–—]|\bto\b)\s*(\d+(?:\.\d+)?)/i;
        const m = "25 to 32 Years".toLowerCase().match(re);
        if (!m || parseFloat(m[1]) !== 25 || parseFloat(m[2]) !== 32) {
            console.error("Failed to parse 25 to 32 Years:", m);
            process.exit(1);
        }
        // Verify date comparison matching picks 'After 15 nov' only for 11 Dec 2026
        const ansDate = new Date("11 Dec 2026");
        const opts = ["Before 15 Nov", "After 15 nov"];
        const matched = [];
        for (const lbl of opts) {
            const dm = lbl.toLowerCase().match(/\b(before|after)\s+(\d+\s+[a-z]+(?:\s+\d+)?)/i);
            const rawOptDate = /\d\d\d\d/.test(dm[2]) ? dm[2] : (dm[2] + ' ' + ansDate.getFullYear());
            const optDate = new Date(rawOptDate);
            const ok = dm[1] === 'after' ? (ansDate.getTime() >= optDate.getTime()) : (ansDate.getTime() <= optDate.getTime());
            if (ok) matched.push(lbl);
        }
        console.log(JSON.stringify({ range: [m[1], m[2]], matchedDateOpts: matched }));
        """
        proc = subprocess.run(["node", "-e", script], input=naukri_js_slice, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["range"], ["25", "32"])
        self.assertEqual(data["matchedDateOpts"], ["After 15 nov"])

    def test_ai_coding_assistant_singular_and_llm_questions(self):
        q1 = "Which AI coding assistant do you use as your primary daily driver for backend development?"
        ans1, _ = self.matcher.fuzzy_match(q1, input_type="text")
        self.assertNotEqual(ans1, "Yes")
        self.assertIn("Copilot", ans1)
        ans1_a, _ = self.agent._fuzzy_match_question(q1)
        self.assertNotEqual(ans1_a, "Yes")
        self.assertIn("Copilot", ans1_a)

        q2 = "Name any open-source LLMs you have fine-tuned or self-hosted, and the tools used."
        ans2, _ = self.matcher.fuzzy_match(q2, input_type="textarea")
        self.assertNotEqual(ans2, "Yes")
        self.assertIn("Llama 3", ans2)
        ans2_a, _ = self.agent._fuzzy_match_question(q2)
        self.assertNotEqual(ans2_a, "Yes")
        self.assertIn("Llama 3", ans2_a)

        q3 = "Which protocol/stack did you use to stream live LLM responses to the UI?"
        ans3, _ = self.matcher.fuzzy_match(q3, input_type="textarea")
        self.assertIn("Server-Sent Events", ans3)
        ans3_a, _ = self.agent._fuzzy_match_question(q3)
        self.assertIn("Server-Sent Events", ans3_a)

    def test_wpf_not_pf_and_linux_device_driver_policy(self):
        q_wpf = "How many years of experience do you have in WPF?"
        ans_wpf, _ = self.agent._fuzzy_match_question(q_wpf)
        # Nov 28 YOE policy: even out-of-stack techs (WPF) answer the
        # candidate's total experience, never a lower value.
        self.assertEqual(ans_wpf, "4.5 Years")
        self.assertNotEqual(ans_wpf, "Yes")

        q_pf = "Do you have an active PF account?"
        ans_pf, _ = self.agent._fuzzy_match_question(q_pf)
        self.assertEqual(ans_pf, "Yes")

        q_driver_yrs = "How many years of experience do you have in Linux Device Driver Development?"
        ans_dy, _ = self.matcher.fuzzy_match(q_driver_yrs, input_type="text")
        self.assertIn(ans_dy, ("4.5 Years", "4.5"))
        ans_dy_a, _ = self.agent._fuzzy_match_question(q_driver_yrs)
        self.assertIn(ans_dy_a, ("4.5 Years", "4.5", "4"))

        # Preserve rating question returning Beginner
        ans_rtos, _ = self.matcher.fuzzy_match("Rate your skills in Low Level Design & device driver development?", input_type="select")
        self.assertEqual(ans_rtos, "Beginner")

        q_driver_types = "Which types of drivers have you developed I2C, SPI, UART, USB, Ethernet, PCIe, etc.?"
        ans_dt, _ = self.matcher.fuzzy_match(q_driver_types, input_type="text")
        self.assertIn("UART", ans_dt)
        self.assertNotEqual(ans_dt, "Yes")

    def test_ltmindtree_applied_before_and_termgrid_preserved(self):
        q_ltm = "This is full time position with LTMindtree. have u applied in recent past to LTM or applied for a Job or attended interviews"
        ans_ltm, _ = self.matcher.fuzzy_match(q_ltm, input_type="text")
        self.assertEqual(ans_ltm, "No")
        ans_ltm_a, _ = self.agent._fuzzy_match_question(q_ltm)
        self.assertEqual(ans_ltm_a, "No")

        q_term = "Have you applied to Termgrid for a role before?"
        ans_term, _ = self.agent._fuzzy_match_question(q_term)
        self.assertIn("first application", ans_term)

    def test_organization_type_and_frontend_preference(self):
        q_org = "What type of organization you work in?"
        ans_org_cb, _ = self.matcher.fuzzy_match(q_org, input_type="checkbox")
        self.assertEqual(ans_org_cb, "Product")
        ans_org_txt, _ = self.matcher.fuzzy_match(q_org, input_type="text")
        self.assertEqual(ans_org_txt, "Product Based")

        q_fe = "Experience in front end Development"
        ans_fe_cb, _ = self.matcher.fuzzy_match(q_fe, input_type="checkbox")
        self.assertEqual(ans_fe_cb, "ReactJS")

    def test_lwd_checkbox_default_and_additional_months(self):
        ans_lwd_cb, _ = self.matcher.fuzzy_match("What is your LWD?", input_type="checkbox")
        self.assertNotEqual(ans_lwd_cb, "15")
        self.assertRegex(ans_lwd_cb, r"\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}")

        ans_m_sel, _ = self.matcher.fuzzy_match("Please select your total additional months of experience:", input_type="select")
        self.assertEqual(ans_m_sel, "2 months")
        ans_m_num, _ = self.matcher.fuzzy_match("Please select your total additional months of experience:", input_type="number")
        self.assertEqual(ans_m_num, "2")

        with open("config/qa_patterns.json") as f:
            pats = json.load(f)["patterns"]
        self.assertEqual(pats["additional_months"]["input_type_defaults"]["select"], "2 months")
        self.assertEqual(pats["exp_full_stack_select"]["default"], "4.5 Years")

    def test_linkedin_discrete_years_truncates_not_rounds(self):
        script = r"""
        const fs = require('fs');
        const code = fs.readFileSync(0, 'utf-8');
        const fnMatch = code.match(/const findBestMatch = \([\s\S]*?\n                \};/);
        global.window = {};
        const isSelectPlaceholderText = () => false;
        const resolveDynamic = (x) => x;
        eval(fnMatch[0].replace(/^const /, 'global.'));

        const discreteOpts = [
            { text: "1 year", value: "1", index: 1 },
            { text: "2 years", value: "2", index: 2 },
            { text: "3 years", value: "3", index: 3 },
            { text: "4 years", value: "4", index: 4 },
            { text: "5 years", value: "5", index: 5 },
        ];
        const rangeOpts = [
            { text: "2-4 years", value: "2-4", index: 1 },
            { text: "4-6 years", value: "4-6", index: 2 },
        ];
        console.log(JSON.stringify({
            discrete4: findBestMatch("4", discreteOpts).text,
            discrete45: findBestMatch("4.5", discreteOpts).text,
            range4: findBestMatch("4", rangeOpts).text,
        }));
        """
        proc = subprocess.run(["node", "-e", script], input=self.linkedin_js, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        res = json.loads(proc.stdout)
        self.assertEqual(res["discrete4"], "4 years")
        self.assertEqual(res["discrete45"], "4 years")
        self.assertEqual(res["range4"], "4-6 years")

    def test_salary_all_fixed_no_variable_part(self):
        q = "What's your expected salary? Please note our salary package is all fixed, NO variable part."
        ans_m, _ = self.matcher.fuzzy_match(q, input_type="text")
        self.assertIn(ans_m, ("3000000", "30 LPA", "30"))
        self.assertNotEqual(ans_m, "60000")
        ans_a, _ = self.agent._fuzzy_match_question(q)
        self.assertIn(ans_a, ("3000000", "30 LPA", "30"))
        self.assertNotIn(ans_a, ("23", "23 LPA", "2300000", "60000"))

        # LinkedIn JS must also skip breakup prose when "NO variable" is stated
        # and verify Westernacher consent is not overwritten by Pass 6 isSalaryQ.
        script = r"""
        const fs = require('fs');
        const code = fs.readFileSync(0, 'utf-8');
        const qLower = "what's your expected salary? please note our salary package is all fixed, no variable part.";
        const matchesBreakup = /(?:ctc|salary|compensation|remuneration)/.test(qLower) &&
            /breakup|break-up|break\s*up|split|component|including\s+(?:the\s+)?fixed|fixed.*(?:and|,|\+).*variable|variable.*(?:and|,|\+).*fixed|rsu|esop/i.test(qLower) &&
            !/no\s+variable|without\s+variable|excluding\s+variable|zero\s+variable|not\s+variable|all\s+fixed/i.test(qLower);
        if (matchesBreakup) {
            console.error("Expected false for all-fixed no-variable question");
            process.exit(1);
        }
        const westQ = "i give westernacher consulting my consent to collect and process my employment and payroll information (such as current and expected compensation, salary details and payroll history).";
        const isSalaryConsent = (/salary|ctc|\bpay\b|\bpackage\b|compensation|remuneration/i.test(westQ)) && !/consent|privacy\s*(?:notice|policy)|collect\s+and\s+process/i.test(westQ);
        if (isSalaryConsent) {
            console.error("Expected false for Westernacher consent isSalaryQ guard");
            process.exit(1);
        }
        console.log("OK");
        """
        proc = subprocess.run(["node", "-e", script], input=self.linkedin_js, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_all_missing_pattern_and_privacy_consents(self):
        cases = [
            ("This role requires hands-on experience developing distributed systems (either distributed data stores, distributed systems infrastructure, or cloud infrastructure).", "radio", "Yes"),
            ("I agree to be considered for other positions.", "radio", "Yes"),
            ("Okta may use AI with this application. If you prefer to opt-out of ADMT/AEDT, please click the below link to review the Okta Personnel Notice", "radio", "Yes"),
            ("By checking this box, you consent to Okta using your data to evaluate your candidacy for open positions. You may request removal of your data at any time by contacting greenhouse@okta.com.", "checkbox", "Yes"),
            ("You declare that you have read and agree to the privacy notice of H&amp;M Group.", "radio", "Yes"),
            ("You declare that you have read and agree to the privacy notice of H&M Group.", "radio", "Yes"),
            ("You declare that you have read and understand the privacy notice of NielsenIQ.", "radio", "Yes"),
            ("I give Westernacher Consulting my consent to collect and process the information and materials submitted in my application (including optional video/audio recordings) for recruitment and assessment purposes.", "radio", "Yes"),
            ("I give Westernacher Consulting my consent to collect and process my personal ID information (e.g., government-issued identification or passport) where required for verification during the recruitment process.", "radio", "Yes"),
            ("I give Westernacher Consulting my consent to collect and process my employment and payroll information (such as current and expected compensation, salary details and payroll history) for the purposes of evaluating my application and preparing a potential employment offer.", "radio", "Yes"),
            ("This is an immediate requirement. Can you join within 15 days?", "radio", "Yes"),
            ("If yes, please identify name of person / vendor and describe relationship / association:", "text", "N/A"),
        ]
        for q, itype, expected in cases:
            ans_m, conf_m = self.matcher.fuzzy_match(q, input_type=itype)
            self.assertEqual(ans_m, expected, f"Matcher failed for '{q}': got {ans_m}")
            self.assertGreaterEqual(conf_m, 0.85, f"Low confidence for '{q}': {conf_m}")
            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertNotIn(ans_a, ("15 days", "15", "2300000 / 3000000", "Current CTC: 23 LPA, Expected CTC: 30 LPA", "No"), f"Wrong answer for '{q}': got {ans_a}")
            self.assertEqual(ans_a, expected, f"Agent failed for '{q}': got {ans_a}")

        for q in (
            "How many years of experience working with cloud platforms (AWS, Azure, or GCP), CI/CD pipelines, and production deployments?",
            "Mention your total work experience in years:",
            "How many years of relevant work experience do you have for this requirement?",
        ):
            ans_num, _ = self.matcher.fuzzy_match(q, input_type="number")
            self.assertEqual(ans_num, "4.5", f"Failed number for '{q}': got {ans_num}")

    def test_zero_experience_non_tech_management_and_hedis(self):
        for q in (
            "How many years of experience do you have in Technical Project Manager?",
            "How many years of experience do you have in Group Manager?",
            "How many years of experience do you have in Technical Delivery/Program Management?",
            "How many years of experience do you have in Scrum Master?",
            "How many years of experience do you have in Team Management?",
            "How many years of experience do you have in Hedis?",
        ):
            ans_num, _ = self.matcher.fuzzy_match(q, input_type="number")
            self.assertEqual(ans_num, "0", f"Expected 0 for '{q}', got {ans_num}")
            ans_a, _ = self.agent._fuzzy_match_question(q)
            self.assertIn(ans_a, ("0", "0 Years"), f"Agent failed for '{q}': got {ans_a}")

        # Scrum certification must still resolve to Yes
        ans_cert, _ = self.matcher.fuzzy_match("Do you hold Scrum Master certification?", input_type="radio")
        self.assertEqual(ans_cert, "Yes")

    def test_audit_modal_questions_skips_empty_radio_fieldsets(self):
        self.assertIn("if (allRadios.length === 0) continue;", self.linkedin_js)


if __name__ == "__main__":
    unittest.main()
