"""Main API v1 router that aggregates all sub-routers."""

import logging

from fastapi import APIRouter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1")

from protoforge.api.v1.ai_routes import router as _ai_router
from protoforge.api.v1.auth_routes import router as _auth_router
from protoforge.api.v1.marketplace_routes import router as _marketplace_router
from protoforge.api.v1.benchmark_routes import router as _benchmark_router
from protoforge.api.v1.data_closure_routes import router as _data_closure_router
from protoforge.api.v1.compliance_routes import router as _compliance_router
from protoforge.api.v1.diagnostics_routes import router as _diagnostics_router
from protoforge.api.v1.device_routes import router as _device_router
from protoforge.api.v1.edgelite_routes import router as _edgelite_router
from protoforge.api.v1.fault_routes import router as _fault_router
from protoforge.api.v1.forward_routes import router as _forward_router
from protoforge.api.v1.integration import router as _integration_router
from protoforge.api.v1.log_routes import router as _log_router
from protoforge.api.v1.protocol_routes import router as _protocol_router
from protoforge.api.v1.recorder_routes import router as _recorder_router
from protoforge.api.v1.rule_chain_routes import router as _rule_chain_router
from protoforge.api.v1.rule_template_routes import router as _rule_template_router
from protoforge.api.v1.scenario_routes import router as _scenario_router
from protoforge.api.v1.system_routes import router as _system_router
from protoforge.api.v1.template_routes import router as _template_router
from protoforge.api.v1.test_plan_routes import router as _test_plan_router
from protoforge.api.v1.test_routes import router as _test_router
from protoforge.api.v1.webhook_routes import router as _webhook_router

router.include_router(_protocol_router)
router.include_router(_device_router)
router.include_router(_scenario_router)
router.include_router(_template_router)
router.include_router(_log_router)
router.include_router(_edgelite_router)
router.include_router(_integration_router)
router.include_router(_test_router)
router.include_router(_ai_router)
router.include_router(_marketplace_router)
router.include_router(_auth_router)
router.include_router(_benchmark_router)
router.include_router(_data_closure_router)
router.include_router(_forward_router)
router.include_router(_recorder_router)
router.include_router(_webhook_router)
router.include_router(_system_router)
router.include_router(_fault_router)
router.include_router(_test_plan_router)
router.include_router(_compliance_router)
router.include_router(_diagnostics_router)
router.include_router(_rule_chain_router)
router.include_router(_rule_template_router)
