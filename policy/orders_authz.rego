package orders_authz

import rego.v1

# PDP cho serving.orders_agent, cùng thứ tự lý do với starter/governance.py::decide.
# Từ chối mặc định: mọi nhánh không khớp đều deny.

default allow := false

default reason := "UNKNOWN_PRINCIPAL"

# Principal phải đến từ registry tin cậy và trùng danh tính trong request.
known_principal if {
	is_object(input.principal)
	input.principal.principal_id == input.request.principal_id
}

# Vùng được cấp lấy từ registry; vùng tự khai trong request chỉ được so khớp, không được tin.
region_matches if {
	granted := input.principal.region
	is_string(granted)
	input.request.region == granted
}

reason := "UNKNOWN_PRINCIPAL" if {
	not known_principal
} else := "ROLE_DENIED" if {
	not input.principal.role == "agent"
} else := "ACTION_DENIED" if {
	not input.request.action == "read"
} else := "RESOURCE_DENIED" if {
	not input.request.resource == "orders_agent"
} else := "REGION_DENIED" if {
	not region_matches
} else := "ALLOW_REGION"

allow if reason == "ALLOW_REGION"

# Chỉ công bố vùng tin cậy khi quyết định là cho phép.
region := input.principal.region if allow
