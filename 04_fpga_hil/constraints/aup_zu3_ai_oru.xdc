# ==============================================================================
# Physical Pin Constraints: Real Digital AUP-ZU3 (xczu3eg-sfvc784-2-e)
# Option A: `open-6g-ai-oru-7p2x` — Split-7.2x AI-Native Digital O-RU Core
# ==============================================================================

set_property -dict {PACKAGE_PIN AF12 IOSTANDARD LVCMOS18} [get_ports {pl_led[0]}]
set_property -dict {PACKAGE_PIN AE12 IOSTANDARD LVCMOS18} [get_ports {pl_led[1]}]
set_property -dict {PACKAGE_PIN AD11 IOSTANDARD LVCMOS18} [get_ports {pl_led[2]}]
set_property -dict {PACKAGE_PIN AC11 IOSTANDARD LVCMOS18} [get_ports {pl_led[3]}]
