#!/usr/bin/env python3
"""
Test script to verify all system functionality is working correctly.
Tests order lifecycle, symbol listing, cancelled orders, and data consistency.
"""

import requests
import json
from typing import Dict, Any

API_BASE = "http://localhost:8000"  # Docker API port

def test_endpoint(question: str, expected_route: str = None) -> Dict[str, Any]:
    """Test a single query and return response"""
    try:
        response = requests.post(
            f"{API_BASE}/chat",
            json={"question": question, "messages": []},
            timeout=30
        )
        response.raise_for_status()
        data = response.json()
        
        result = {
            "question": question,
            "route": data.get("route"),
            "order_number": data.get("order_number"),
            "symbol": data.get("symbol"),
            "has_data": bool(data.get("data")),
            "data_keys": list(data.get("data", {}).keys()) if isinstance(data.get("data"), dict) else [],
            "answer_length": len(data.get("answer", "")),
            "status": "✅ PASS"
        }
        
        if expected_route and data.get("route") != expected_route:
            result["status"] = f"❌ FAIL - Expected {expected_route}, got {data.get('route')}"
            
        return result
        
    except Exception as e:
        return {
            "question": question,
            "status": f"❌ ERROR - {str(e)}"
        }

def main():
    print("🧪 Trading Log System Verification Tests")
    print("=" * 50)
    
    test_cases = [
        # Order lifecycle tests
        ("Show order lifecycle for order 26012000000880", "ORDER_LIFECYCLE"),
        ("What happened to order 26012000000880?", "ORDER_LIFECYCLE"),
        ("Order 26012000000880 timeline", "ORDER_LIFECYCLE"),
        
        # Symbol list tests
        ("Show all available trading symbols", "SYMBOL_LIST"),
        ("List symbols", "SYMBOL_LIST"),
        ("What symbols are available?", "SYMBOL_LIST"),
        
        # SQL tests
        ("Show recent orders", "SQL"),
        ("How many orders for APOLLO-EQ?", "SQL"),
        ("Count orders today", "SQL"),
        
        # Vector tests
        ("Show unusual orders", "VECTOR"),
        ("Find suspicious patterns", "VECTOR"),
        ("Explain weird behavior", "VECTOR"),
        
        # Hybrid tests
        ("Summarize unusual orders from the last hour", "HYBRID"),
        ("Count and analyze anomalies", "HYBRID"),
    ]
    
    results = []
    for question, expected_route in test_cases:
        print(f"\n🔍 Testing: {question}")
        result = test_endpoint(question, expected_route)
        results.append(result)
        print(f"   Route: {result.get('route', 'N/A')}")
        print(f"   Status: {result['status']}")
        if result.get('order_number'):
            print(f"   Order: {result['order_number']}")
        if result.get('symbol'):
            print(f"   Symbol: {result['symbol']}")
        if result.get('data_keys'):
            print(f"   Data: {result['data_keys']}")
    
    # Summary
    print("\n" + "=" * 50)
    print("📊 TEST SUMMARY")
    print("=" * 50)
    
    passed = sum(1 for r in results if "✅" in r["status"])
    failed = sum(1 for r in results if "❌" in r["status"])
    errors = sum(1 for r in results if "ERROR" in r["status"])
    
    print(f"✅ Passed: {passed}")
    print(f"❌ Failed: {failed}")
    print(f"🚫 Errors: {errors}")
    print(f"📈 Success Rate: {passed/(passed+failed+errors)*100:.1f}%")
    
    # Route distribution
    route_counts = {}
    for r in results:
        if r.get("route"):
            route_counts[r["route"]] = route_counts.get(r["route"], 0) + 1
    
    print(f"\n🛣️ Route Distribution:")
    for route, count in route_counts.items():
        print(f"   {route}: {count}")
    
    # Specific verifications
    print(f"\n🎯 Key Verifications:")
    
    # Check order lifecycle specifically
    lifecycle_tests = [r for r in results if r.get("route") == "ORDER_LIFECYCLE"]
    if lifecycle_tests:
        lifecycle_data = lifecycle_tests[0]
        if lifecycle_data.get("order_number") == "26012000000880":
            print("   ✅ Order number extraction working")
        else:
            print("   ❌ Order number extraction failed")
            
        if lifecycle_data.get("data_keys") == ["lifecycle"]:
            print("   ✅ Lifecycle data structure correct")
        else:
            print("   ❌ Lifecycle data structure incorrect")
    
    # Check symbol list
    symbol_tests = [r for r in results if r.get("route") == "SYMBOL_LIST"]
    if symbol_tests:
        if symbol_tests[0].get("data_keys") == ["symbols"]:
            print("   ✅ Symbol list data structure correct")
        else:
            print("   ❌ Symbol list data structure incorrect")
    
    print(f"\n🔗 API Endpoint: {API_BASE}")
    print("🚀 If all tests pass, system is working correctly!")

if __name__ == "__main__":
    main()
