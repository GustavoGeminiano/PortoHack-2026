"""Unit and integration tests for the DataWave API (FastAPI / HTTP Server)."""
import json
import unittest


class TestDatawaveAPI(unittest.TestCase):
    def test_dynamic_calculation_base_scenarios(self):
        """Validates that the engine dynamically calculates demo scenarios."""
        from datawave.main import calculate_dynamic_scenario, load_mock_scenarios

        raw_scenarios = load_mock_scenarios()
        self.assertEqual(len(raw_scenarios), 5)

        # Test Scenario 1 calculation (Pesticides - Dry Port wins)
        c1 = calculate_dynamic_scenario(raw_scenarios[0])
        self.assertIn("quay_total", c1)
        self.assertIn("dry_port_total", c1)
        self.assertIn("savings", c1)
        self.assertIn("decision_title", c1)
        prob_val = int(c1["retention_prob"].replace("%", ""))
        self.assertGreaterEqual(prob_val, 60)

        # Test Scenario 4 calculation (AEO Polymers - Quay wins)
        c4 = calculate_dynamic_scenario(raw_scenarios[3])
        self.assertIn("Quay", c4["decision_title"])

    def test_custom_simulation_endpoint(self):
        """Validates on-demand custom simulation via engine."""
        from datawave.main import run_custom_simulation

        payload = {
            "ncm": "8481.80.95",
            "description": "Industrial valves",
            "batch_value_usd": 50000.0,
            "container_count": 1,
            "free_time_days": 7,
            "demurrage_daily_usd": 150.0,
            "exchange_rate_usd_brl": 5.20,
            "consenting_agency": False,
            "aeo_operator": True,
            "discrepancies": [],
        }
        res = run_custom_simulation(payload)
        self.assertEqual(res["recommended_option"], "QUAY")
        self.assertGreater(res["expected_quay_cost_brl"], 0)

    def test_assistant_chat(self):
        """Validates that the consultative assistant responds technically about risk, costs, and decision."""
        from datawave.main import generate_assistant_response, reply_agent_chat

        resp_risk = generate_assistant_response("what is the retention risk for this batch?", scenario_idx=0)
        self.assertIn("retention probability", resp_risk.lower())

        resp_cost = generate_assistant_response("how much does it cost at quay vs dry port?", scenario_idx=0)
        self.assertIn("quay", resp_cost.lower())
        self.assertIn("dry port", resp_cost.lower())

        resp_decision = generate_assistant_response("what is the final recommendation?", scenario_idx=0)
        self.assertIn("recommendation", resp_decision.lower())

        chat_dict = reply_agent_chat("what is the risk?", scenario_idx=0)
        self.assertIn("duration_ms", chat_dict)
        self.assertIn("response_time_s", chat_dict)
        self.assertIn("source", chat_dict)
        self.assertGreaterEqual(chat_dict["duration_ms"], 0)

    def test_pipeline_execution_endpoint(self):
        """Validates that the pipeline can be triggered via endpoint with agent integration."""
        from datawave.pipeline import run_datawave_pipeline

        payload = {
            "ncm": "8481.80.95",
            "description": "Industrial valves",
            "batch_value_usd": 50000.0,
            "container_count": 1,
            "use_agent": True,
        }
        res = run_datawave_pipeline(payload, use_agent=True)
        self.assertTrue(res["trace_id"].startswith("DW-"))
        self.assertIn("agent_mode", res)
        self.assertIn("opinion", res)
        self.assertTrue(res["opinion"]["valid"])
        self.assertIn("duration_ms", res)
        self.assertIn("response_time_s", res)
        self.assertGreaterEqual(res["duration_ms"], 0)

    def test_process_spreadsheet_endpoint(self):
        """Validates that the broker endpoint processes the spreadsheet with the Logcomex Agent."""
        from datawave.pipeline import run_datawave_pipeline

        csv_spreadsheet = """ncm,description,quantity,total_value_usd,bl_gross_weight_kg,packing_gross_weight_kg,incoterm,discharge_port
2204.21.00,Casal Branco Red Wine,1200,68500.0,14500.0,14050.0,FOB,Santos
"""
        payload = {"spreadsheet_csv": csv_spreadsheet, "use_agent": True}
        res = run_datawave_pipeline(payload, spreadsheet_csv=csv_spreadsheet, use_agent=True)
        self.assertEqual(res["operation"]["ncm"], "2204.21.00")
        self.assertEqual(res["operation"]["batch_value_usd"], 68500.0)
        self.assertIn("correction_plan", res)
        self.assertGreaterEqual(res["correction_plan"]["total_pending"], 1)

    def test_agent_status_endpoint(self):
        """Validates that the Logcomex DataWave Agent connection info is returned properly."""
        from datawave import main
        if main.app is not None:
            status = main.api_agent_status()
            self.assertIn(status["status"], ("ONLINE", "ONLINE_LOCAL"))
            self.assertEqual(status["agent_id"], "c2322f9c-41e2-4bf8-8fe5-3bd93f4063d4")
            self.assertEqual(status["agent_name"], "DataWave Agent")
            self.assertEqual(status["company"], "Data Wave")
            self.assertIn("Comexstat | Brazil Import & Export", status["skills"])

    def test_http_server_endpoints(self):
        """Starts the HTTP server on a test port and validates GET requests."""
        import http.server
        import socket
        import socketserver
        import threading
        import urllib.request

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]

        from datawave import main

        server_ready = threading.Event()
        httpd = None

        def start_srv():
            nonlocal httpd

            class TestHandler(http.server.SimpleHTTPRequestHandler):
                def end_headers(self):
                    self.send_header("Access-Control-Allow-Origin", "*")
                    super().end_headers()

                def do_GET(self):
                    if self.path == "/" or self.path.startswith("/api/scenarios"):
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json")
                        self.end_headers()
                        if self.path == "/":
                            self.wfile.write(b"<!DOCTYPE html><html><body>OK</body></html>")
                        else:
                            scenarios = [main.calculate_dynamic_scenario(c) for c in main.load_mock_scenarios()]
                            self.wfile.write(json.dumps(scenarios).encode("utf-8"))
                    else:
                        super().do_GET()

            httpd = socketserver.TCPServer(("127.0.0.1", port), TestHandler)
            server_ready.set()
            httpd.serve_forever()

        t = threading.Thread(target=start_srv, daemon=True)
        t.start()
        server_ready.wait(timeout=3.0)

        # 1. Test GET /
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as resp:
            self.assertEqual(resp.status, 200)
            body = resp.read().decode("utf-8")
            self.assertIn("OK", body)

        # 2. Test GET /api/scenarios
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/scenarios") as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(len(data), 5)
            self.assertIn("quay_total", data[0])

        if httpd:
            httpd.shutdown()

    def test_screen4_chat_global_session_context(self):
        """Validates that Screen 4 chat accesses global context from other screens (spreadsheet, routes, costs, discrepancies)."""
        from datawave import main

        csv_audit = """ncm,description,quantity,total_value_usd,bl_gross_weight_kg,packing_gross_weight_kg,incoterm,discharge_port,origin,final_destination
3808.93.29,Concentrated Glyphosate Herbicide,2,128500.0,22500.0,22100.0,FOB,Santos,China (Qingdao),Anapolis/GO (DAA)
"""
        payload_sheet = {"csv_content": csv_audit, "use_agent": True, "use_mcp": False}
        main.process_broker_spreadsheet_api(payload_sheet)

        # 1. Verify last_pipeline_result was updated in memory
        last = main.get_last_pipeline_result()
        self.assertIsNotNone(last)
        self.assertEqual(last["operation"]["ncm"], "3808.93.29")
        self.assertIn("Qingdao", last["trade_route"]["formatted_route"])

        # 2. Ask about the audited spreadsheet route
        resp_route = main.reply_agent_chat({"message": "what is the route of the audited spreadsheet?"})
        self.assertIn("response", resp_route)
        self.assertTrue(
            "qingdao" in resp_route["response"].lower() or "anapolis" in resp_route["response"].lower() or "santos" in resp_route["response"].lower(),
            f"Route not found in response: {resp_route['response']}",
        )

        # 3. Ask about discrepancies found
        resp_disc = main.reply_agent_chat({"message": "what discrepancies were found in the audit?"})
        self.assertTrue(
            "discrepanc" in resp_disc["response"].lower() or "weight" in resp_disc["response"].lower() or "catalog" in resp_disc["response"].lower() or "400" in resp_disc["response"] or "450" in resp_disc["response"],
            f"Discrepancy not mentioned: {resp_disc['response']}",
        )

        # 4. Ask about costs and calculated savings
        resp_cost = main.reply_agent_chat({"message": "what is the cost at quay vs dry port and calculated savings?"})
        self.assertTrue(
            "quay" in resp_cost["response"].lower() and "dry port" in resp_cost["response"].lower(),
            f"Costs not cited: {resp_cost['response']}",
        )

        # 5. Send explicit context object from frontend
        custom_context = {
            "operation": {
                "ncm": "8525.80.90",
                "description": "4K Professional Cameras",
                "batch_value_usd": 412000.0,
                "container_count": 1,
                "discrepancies": ["Calibration certificate pending"],
            },
            "trade_route": {
                "formatted_route": "China (Shenzhen) → Santos/SP → Campinas/SP",
            },
            "cost": {
                "recommended_option": "QUAY",
                "expected_quay_cost_brl": 4500.0,
                "expected_dry_port_cost_brl": 8900.0,
                "expected_savings_brl": 4400.0,
            },
        }
        resp_custom = main.reply_agent_chat({
            "message": "what is the merchandise route and what is the recommendation?",
            "context": custom_context,
        })
        self.assertTrue("shenzhen" in resp_custom["response"].lower() or "campinas" in resp_custom["response"].lower())
        self.assertTrue("quay" in resp_custom["response"].lower() or "4,400" in resp_custom["response"])


if __name__ == "__main__":
    unittest.main()
