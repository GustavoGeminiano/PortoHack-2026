"""Unit and integration tests for Module E (Executive Opinion) and Orchestrator Pipeline."""
import unittest

from datawave.engine.cost import generate_recommendation
from datawave.engine.risk import simulate_dwell_monte_carlo
from datawave.schemas import (
    DecisionRecommendation,
    DwellRiskResult,
    ExtractedOperation,
    TariffsConfig,
)


class TestReportAndPipeline(unittest.TestCase):
    def setUp(self):
        self.operation = ExtractedOperation(
            ncm="3808.93.29",
            description="Agricultural Pesticides",
            batch_value_usd=128500.0,
            container_count=1,
            incoterm="FOB",
            discharge_port="Santos",
            discrepancies=["Catalog inconsistency: A01 · Fitness Registration missing"],
        )
        self.tariffs = TariffsConfig(
            exchange_rate_usd_brl=5.50,
            free_time_demurrage_days=5,
            demurrage_daily_usd=150.0,
        )
        self.risk = simulate_dwell_monte_carlo(
            operation=self.operation,
            consenting_agency=True,
            aeo_operator=False,
            free_time_days=5,
            seed=42,
            n_samples=5000,
        )
        self.recommendation = generate_recommendation(
            op=self.operation,
            tariffs=self.tariffs,
            dwell_distribution=self.risk.days_distribution,
        )

    def test_generate_executive_opinion_structure_and_validation(self):
        """Validates that the executive opinion is generated with all sections and passes strict validation."""
        from datawave.engine.report import generate_executive_opinion, validate_report_compliance

        opinion = generate_executive_opinion(
            operation=self.operation,
            tariffs=self.tariffs,
            risk=self.risk,
            recommendation=self.recommendation,
        )

        self.assertIn("TECHNICAL CUSTOMS OPINION", opinion.text)
        self.assertIn("1. OPERATION IDENTIFICATION", opinion.text)
        self.assertIn("2. PREVENTIVE CATALOG AUDIT", opinion.text)
        self.assertIn("3. PROBABILISTIC DWELL-TIME ASSESSMENT", opinion.text)
        self.assertIn("4. COMPARATIVE FINANCIAL MATRIX", opinion.text)
        self.assertIn("5. PRESCRIPTIVE OPINION AND TRANSIT INSTRUCTION", opinion.text)
        self.assertTrue(opinion.valid)

        # Strict validator must approve with zero errors
        valid, inconsistencies = validate_report_compliance(opinion.text, opinion.expected_values)
        self.assertTrue(valid)
        self.assertEqual(len(inconsistencies), 0)

    def test_regex_validator_detects_injected_discrepancy(self):
        """Validates that the regex validator blocks altered monetary numbers in the text."""
        from datawave.engine.report import generate_executive_opinion, validate_report_compliance

        opinion = generate_executive_opinion(
            operation=self.operation,
            tariffs=self.tariffs,
            risk=self.risk,
            recommendation=self.recommendation,
        )

        # Inject a corrupted monetary value into the text
        corrupted_text = opinion.text.replace("BRL 5.50", "BRL 9.99")
        valid, inconsistencies = validate_report_compliance(corrupted_text, opinion.expected_values)
        self.assertFalse(valid)
        self.assertGreater(len(inconsistencies), 0)

    def test_orchestrator_pipeline_full_execution(self):
        """Validates end-to-end execution of the DataWave pipeline."""
        from datawave.pipeline import run_datawave_pipeline

        payload = {
            "ncm": "38089329",
            "description": "Agricultural Pesticides Anapolis",
            "batch_value_usd": 128500.0,
            "container_count": 1,
            "discharge_port": "Santos",
            "free_time_days": 5,
            "demurrage_daily_usd": 150.0,
            "exchange_rate_usd_brl": 5.50,
            "consenting_agency": True,
            "aeo_operator": False,
            "discrepancies": ["A01 missing"],
        }

        result = run_datawave_pipeline(payload)

        self.assertIn("trace_id", result)
        self.assertIn("operation", result)
        self.assertIn("risk", result)
        self.assertIn("cost", result)
        self.assertIn("opinion", result)
        self.assertEqual(result["cost"]["recommended_option"], "DRY_PORT")
        self.assertTrue(result["opinion"]["valid"])

    def test_pipeline_with_integrated_agent(self):
        """Validates that the pipeline runs with the integrated agent client (U1-U4) and logs audit trail."""
        from datawave.pipeline import run_datawave_pipeline

        payload = {
            "ncm": "2204.21.00",
            "description": "Casal Branco Fernao Pires Fine Wine",
            "batch_value_usd": 65000.0,
            "container_count": 1,
            "discharge_port": "Santos",
            "free_time_days": 7,
            "demurrage_daily_usd": 150.0,
            "exchange_rate_usd_brl": 5.50,
            "consenting_agency": True,
            "aeo_operator": False,
        }

        result = run_datawave_pipeline(payload, use_agent=True)
        self.assertIn("trace_id", result)
        self.assertIn("agent_mode", result)
        self.assertIn("agent_data", result)
        self.assertIn("market", result["agent_data"])
        self.assertIn("attributes", result["agent_data"])
        self.assertTrue(result["opinion"]["valid"])
        self.assertIn("correction_plan", result)
        self.assertGreaterEqual(result["correction_plan"]["total_pending"], 1)

    def test_pipeline_with_csv_spreadsheet(self):
        """Validates that the pipeline processes a full CSV spreadsheet with document audit."""
        from datawave.pipeline import run_datawave_pipeline

        csv_data = """ncm,description,quantity,total_value_usd,bl_gross_weight_kg,packing_gross_weight_kg,incoterm,discharge_port
2204.21.00,Casal Branco Wine,1200,68500.0,14500.0,14050.0,FOB,Santos
"""
        payload = {}
        result = run_datawave_pipeline(payload, spreadsheet_csv=csv_data, use_agent=True)
        self.assertEqual(result["operation"]["ncm"], "2204.21.00")
        self.assertEqual(result["operation"]["batch_value_usd"], 68500.0)
        self.assertTrue(any("450" in d for d in result["operation"]["discrepancies"]))
        self.assertIn("correction_plan", result)
        corrections = result["correction_plan"]["corrections"]
        self.assertTrue(any(c["category"] == "Documentary" for c in corrections))

    def test_pipeline_with_trade_route_and_timeline(self):
        """Validates that the pipeline builds trade_route and timeline with 3 operational stages."""
        from datawave.pipeline import run_datawave_pipeline

        payload = {
            "ncm": "38089329",
            "description": "Crop herbicides",
            "batch_value_usd": 128500.0,
            "free_time_days": 5,
        }
        result = run_datawave_pipeline(payload, use_agent=True)
        self.assertIn("trade_route", result)
        route = result["trade_route"]
        self.assertIn("origin", route)
        self.assertIn("discharge_port", route)
        self.assertIn("final_destination", route)
        self.assertIn("formatted_route", route)
        self.assertTrue("China" in route["origin"] or "China" in route["formatted_route"])
        self.assertTrue("Santos" in route["discharge_port"] or "Santos" in route["formatted_route"])
        self.assertTrue("Anapolis" in route["final_destination"] or "Anapolis" in route["formatted_route"])

        self.assertIn("timeline", result)
        timeline = result["timeline"]
        self.assertEqual(len(timeline), 3)
        self.assertEqual(timeline[0]["day_range"], "0 to 5 days")
        self.assertIn("Free Time", timeline[0]["phase"])
        self.assertTrue(any(term in timeline[1]["phase"] for term in ["Verification", "Retention", "Inspection", "MAPA"]))
        self.assertTrue(any(term in timeline[2]["phase"] for term in ["Final Delivery", "Clearance", "Transit"]))

    def test_dynamic_timeline_generated_by_logcomex_agent(self):
        """Validates that the agent-generated timeline varies by NCM and profile, without fixed 7-day chunks."""
        from datawave.agent_client import FakeAgent
        from datawave.engine.report import generate_timeline_via_logcomex_agent

        client = FakeAgent()

        # Test 1: NCM 3808 (Agricultural Pesticides / MAPA)
        op_3808 = ExtractedOperation(
            ncm="3808.93.29",
            description="Glyphosate herbicide",
            batch_value_usd=128500.0,
            discharge_port="Santos",
            final_destination="Anapolis/GO (DAA)",
        )
        risk_3808 = DwellRiskResult(
            most_likely_channel="red",
            mean_dwell=14.5,
            p50_dwell=12.0,
            p90_dwell=17.0,
            free_time_breach_probability=0.82,
            days_distribution={10: 0.1, 14: 0.4, 17: 0.5},
            parameters_source="agent",
        )
        tariffs_3808 = TariffsConfig(free_time_demurrage_days=5, demurrage_daily_usd=120.0)
        rec_3808 = DecisionRecommendation(
            recommended_option="DRY_PORT",
            expected_quay_cost_brl=69271.12,
            expected_dry_port_cost_brl=4235.12,
            expected_savings_brl=65036.0,
            free_time_breach_probability=0.82,
            p90_dwell_days=17,
            justification="Critical phytosanitary retention.",
        )

        timeline_3808 = generate_timeline_via_logcomex_agent(client, op_3808, risk_3808, tariffs_3808, rec_3808)
        self.assertEqual(len(timeline_3808), 3)
        self.assertEqual(timeline_3808[0].day_range, "0 to 5 days")
        self.assertEqual(timeline_3808[1].day_range, "5 to 17 days")
        self.assertEqual(timeline_3808[2].day_range, "17+ days")
        self.assertTrue("MAPA" in timeline_3808[1].phase or "Red" in timeline_3808[1].phase)

        # Test 2: NCM 8525 (Electronics / RFB Yellow Channel)
        op_8525 = ExtractedOperation(
            ncm="8525.80.90",
            description="Digital cameras",
            batch_value_usd=412000.0,
            discharge_port="Santos",
            final_destination="Sao Paulo/SP",
        )
        risk_8525 = DwellRiskResult(
            most_likely_channel="yellow",
            mean_dwell=5.5,
            p50_dwell=4.2,
            p90_dwell=11.0,
            free_time_breach_probability=0.45,
            days_distribution={4: 0.3, 6: 0.5, 11: 0.2},
            parameters_source="agent",
        )
        tariffs_8525 = TariffsConfig(free_time_demurrage_days=7, demurrage_daily_usd=100.0)
        rec_8525 = DecisionRecommendation(
            recommended_option="QUAY",
            expected_quay_cost_brl=3000.0,
            expected_dry_port_cost_brl=3800.0,
            expected_savings_brl=800.0,
            free_time_breach_probability=0.45,
            p90_dwell_days=11,
            justification="Fast release at quay.",
        )

        timeline_8525 = generate_timeline_via_logcomex_agent(client, op_8525, risk_8525, tariffs_8525, rec_8525)
        self.assertEqual(len(timeline_8525), 3)
        self.assertEqual(timeline_8525[0].day_range, "0 to 7 days")
        self.assertEqual(timeline_8525[1].day_range, "7 to 11 days")
        self.assertEqual(timeline_8525[2].day_range, "11+ days")
        self.assertNotEqual(timeline_3808[1].day_range, timeline_8525[1].day_range)

    def test_authored_timeline_five_fields_all_ncms(self):
        """Validates that the authored timeline accurately populates all 5 fields for multiple NCMs and generics."""
        from datawave.agent_client import FakeAgent
        from datawave.engine.report import generate_timeline_via_logcomex_agent

        client = FakeAgent()

        cases = [
            ("2204.21.00", "Port Wine", 10, 21, "red", "DRY_PORT"),
            ("2106.90.90", "Food supplements", 7, 14, "yellow", "DRY_PORT"),
            ("2905.11.00", "Chemical methanol", 7, 13, "red", "DRY_PORT"),
            ("8481.80.95", "Industrial control valves", 7, 12, "green", "QUAY"),
        ]

        for ncm, desc, ft, p90, channel, option in cases:
            op = ExtractedOperation(ncm=ncm, description=desc, batch_value_usd=80000.0, discharge_port="Santos")
            risk = DwellRiskResult(
                most_likely_channel=channel,
                mean_dwell=p90 - 2,
                p50_dwell=p90 - 4,
                p90_dwell=p90,
                free_time_breach_probability=0.6,
                days_distribution={int(p90): 1.0},
                parameters_source="agent",
            )
            tariffs = TariffsConfig(free_time_demurrage_days=ft, demurrage_daily_usd=150.0)
            rec = DecisionRecommendation(
                recommended_option=option,
                expected_quay_cost_brl=12000.0,
                expected_dry_port_cost_brl=5000.0,
                expected_savings_brl=7000.0,
                free_time_breach_probability=0.6,
                p90_dwell_days=p90,
                justification="Technical opinion",
            )

            timeline = generate_timeline_via_logcomex_agent(client, op, risk, tariffs, rec)
            self.assertEqual(len(timeline), 3)
            for stage in timeline:
                self.assertTrue(bool(stage.day_range), f"empty day_range for NCM {ncm}")
                self.assertTrue(bool(stage.phase), f"empty phase for NCM {ncm}")
                self.assertTrue(bool(stage.quay_status), f"empty quay_status for NCM {ncm}")
                self.assertTrue(bool(stage.dry_port_status), f"empty dry_port_status for NCM {ncm}")
                self.assertTrue(bool(stage.details), f"empty details for NCM {ncm}")


if __name__ == "__main__":
    unittest.main()
