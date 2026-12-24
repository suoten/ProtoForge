<template>
  <n-space vertical>
    <n-space justify="space-between" align="center">
      <div>
        <div class="pf-section-title">{{ t('scenarioEditor.title') }}</div>
        <div class="pf-section-desc">{{ t('scenarioEditor.subtitle') }}</div>
      </div>
      <n-space>
        <n-select v-model:value="selectedScenario" :options="scenarioOptions" :placeholder="t('scenarioEditor.selectScenario')" style="width: 200px" @update:value="loadScenario" />
        <n-button type="primary" @click="saveScenarioLayout" :loading="saving">{{ t('scenarioEditor.saveLayout') }}</n-button>
        <n-button @click="addDeviceNode">{{ t('scenarioEditor.addDevice') }}</n-button>
        <n-button type="success" @click="startScenario" :loading="scenarioLoading" v-if="selectedScenario">{{ t('common.start') }}</n-button>
        <n-button type="warning" @click="stopScenario" :loading="scenarioLoading" v-if="selectedScenario">{{ t('common.stop') }}</n-button>
      </n-space>
    </n-space>

    <div style="height: 600px; border: 1px solid #e0e0e0; border-radius: 4px;">
      <VueFlow v-model:nodes="nodes" v-model:edges="edges" :default-viewport="{ zoom: 0.8 }"
        :min-zoom="0.3" :max-zoom="2" fit-view-on-init @connect="onConnect"
        @node-double-click="onNodeDoubleClick"
        @edge-double-click="onEdgeDoubleClick">
        <Background :gap="20" />
        <Controls />
        <MiniMap />

        <template #node-device="deviceNodeProps">
          <DeviceNode :data="deviceNodeProps.data" />
        </template>

        <template #edge-rule="ruleEdgeProps">
          <RuleEdge v-bind="ruleEdgeProps" />
        </template>
      </VueFlow>
    </div>

    <!-- FIXED(社区反馈 2026-12-23): 两条规则连线重叠时点不到下层 —— 规则列表可独立编辑/删除每条规则 -->
    <n-card v-if="rulesList.length" size="small" :title="`${t('scenarioEditor.ruleList')} (${rulesList.length})`">
      <n-data-table :columns="ruleListColumns" :data="rulesList" size="small" :bordered="false" />
    </n-card>

    <n-modal v-model:show="showAddDeviceModal" preset="card" :title="t('scenarioEditor.addDeviceNode')" style="width: 500px">
      <n-form :model="newNode" label-placement="left" label-width="80">
        <n-form-item :label="t('scenarioEditor.deviceId')">
          <n-input v-model:value="newNode.deviceId" :placeholder="t('scenarioEditor.deviceIdPlaceholder')" />
        </n-form-item>
        <n-form-item :label="t('scenarioEditor.deviceName')">
          <n-input v-model:value="newNode.deviceName" :placeholder="t('scenarioEditor.deviceNamePlaceholder')" />
        </n-form-item>
        <n-form-item :label="t('common.protocol')">
          <n-select v-model:value="newNode.protocol" :options="protocolTypeOptions" @update:value="() => { newNode.templateId = null }" />
        </n-form-item>
        <n-form-item :label="t('scenarioEditor.fromTemplate')">
          <n-select v-model:value="newNode.templateId" :options="templateOptions" clearable :placeholder="t('scenarioEditor.optional')" />
        </n-form-item>
      </n-form>
      <template #action>
        <n-space>
          <n-button @click="showAddDeviceModal = false">{{ t('common.cancel') }}</n-button>
          <n-button type="primary" @click="confirmAddNode">{{ t('common.add') }}</n-button>
        </n-space>
      </template>
    </n-modal>

    <n-modal v-model:show="showRuleModal" preset="card" :title="t('scenarioEditor.configureRule')" style="width: 500px">
      <n-form :model="newRule" label-placement="left" label-width="80">
        <n-form-item :label="t('scenarioEditor.ruleName')">
          <n-input v-model:value="newRule.name" />
        </n-form-item>
        <n-form-item :label="t('scenarioEditor.ruleType')">
          <n-select v-model:value="newRule.ruleType" :options="ruleTypeOptions" :placeholder="t('common.selectPlaceholder')" />
        </n-form-item>
        <n-form-item :label="t('scenarioEditor.sourcePoint')">
          <!-- FIXED(社区反馈 2026-12-23): 源/目标测点改为下拉选择（选项=连线两端设备的点位），tag 模式保留手输兜底 -->
          <n-select v-model:value="newRule.sourcePoint" :options="sourcePointOptions" filterable tag
                    :placeholder="t('scenarioEditor.sourcePointPlaceholder')" />
        </n-form-item>
        <!-- FIXED(社区反馈 2026-12-23): 条件支持多行 AND/OR（后端 threshold/collaboration 均已支持
             {"conditions": [...], "logic": "and|or"}）；operator=changed（变化触发）时为单条件语义 -->
        <n-form-item :label="t('scenarioEditor.condition')">
          <div style="width: 100%">
            <div v-for="(c, i) in newRule.conditions" :key="i" style="display: flex; gap: 6px; margin-bottom: 4px; align-items: center">
              <n-select v-model:value="c.operator" :options="operatorOptions" size="small" style="width: 135px" :placeholder="t('common.selectPlaceholder')" />
              <n-input-number v-model:value="c.value" size="small" style="width: 140px" />
              <n-button v-if="newRule.conditions.length > 1 && i > 0" size="tiny" type="error"
                        @click="newRule.conditions.splice(i, 1)">{{ t('common.delete') }}</n-button>
            </div>
            <div style="display: flex; gap: 8px; align-items: center">
              <n-button size="tiny" dashed @click="newRule.conditions.push({ operator: '>', value: 0 })"
                        v-if="newRule.conditions[0]?.operator !== 'changed'">＋{{ t('scenarioEditor.addCondition') }}</n-button>
              <n-select v-if="newRule.conditions.length > 1" v-model:value="newRule.logic" size="small"
                        :options="logicOptions" style="width: 150px" />
            </div>
          </div>
        </n-form-item>
        <n-form-item :label="t('scenarioEditor.targetPoint')">
          <n-select v-model:value="newRule.targetPoint" :options="targetPointOptions" filterable tag
                    :placeholder="t('scenarioEditor.targetPointPlaceholder')" />
        </n-form-item>
        <n-form-item :label="t('scenarioEditor.actionType')">  <!-- FIXED-P1: 动作类型选择器 -->
          <n-select v-model:value="newRule.actionType" :options="actionTypeOptions" :placeholder="t('common.selectPlaceholder')" style="width: 160px" />
        </n-form-item>
        <!-- v1.21.0+ expression 表达式联动（水厂加药：泵频率×冲程→流量计） -->
        <n-form-item :label="t('scenarioEditor.expressionLabel')" v-if="newRule.actionType === 'expression'">
          <n-input v-model:value="newRule.expression" type="textarea" :rows="2" placeholder="value * src('pump_stroke') / 100 * 3.6" />
        </n-form-item>
        <n-alert v-if="newRule.actionType === 'expression'" type="info" :bordered="false" style="margin-bottom:8px">
          <div style="font-size:12px;line-height:1.6">{{ t('scenarioEditor.expressionHint') }}</div>
        </n-alert>
        <n-form-item :label="t('scenarioEditor.targetValue')" v-if="newRule.actionType === 'set'">
          <n-input v-model:value="newRule.targetValue" :placeholder="t('scenarioEditor.targetValuePlaceholder')" />
        </n-form-item>
        <n-form-item :label="t('scenarioEditor.cooldown')">
          <n-input-number v-model:value="newRule.cooldown" :min="0" style="width: 120px" />
        </n-form-item>
      </n-form>
      <template #action>
        <n-space>
          <!-- FIXED(社区反馈 2026-12-23): 编辑已有规则时可直接删除（重叠连线选不中的兜底入口） -->
          <n-button v-if="editingEdgeId" type="error" @click="deleteEditingRule">{{ t('common.delete') }}</n-button>
          <n-button @click="showRuleModal = false">{{ t('common.cancel') }}</n-button>
          <n-button type="primary" @click="confirmRule">{{ t('common.confirm') }}</n-button>
        </n-space>
      </template>
    </n-modal>

    <n-modal v-model:show="showPointsModal" preset="card" :title="t('scenarioEditor.pointEditTitle', { name: editingDevice.label || '' })" style="width: 700px">
      <n-space vertical>
        <n-button size="small" type="primary" @click="addPoint">{{ t('scenarioEditor.addPoint') }}</n-button>
        <n-data-table :columns="pointEditColumns" :data="editingPoints" :bordered="false" size="small" />
      </n-space>
      <template #action>
        <n-space>
          <n-button @click="showPointsModal = false">{{ t('common.cancel') }}</n-button>
          <n-button type="primary" @click="savePoints">{{ t('scenarioEditor.savePoints') }}</n-button>
        </n-space>
      </template>
    </n-modal>
  </n-space>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount, h, defineComponent } from 'vue'
import { VueFlow, useVueFlow, Handle, BaseEdge, EdgeLabelRenderer, getBezierPath, Position } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import { MiniMap } from '@vue-flow/minimap'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'
import '@vue-flow/controls/dist/style.css'
import '@vue-flow/minimap/dist/style.css'
import {
  NSpace, NButton, NSelect, NModal, NForm, NFormItem, NInput, NInputNumber,
  NTag, NDataTable, NCard, useMessage, useDialog
} from 'naive-ui'
import { useRoute, onBeforeRouteLeave } from 'vue-router'
import api from '../api.js'
import { useI18n } from '../i18n.js'
import { protocolColors, dataTypeOptions, generatorTypeOptions } from '../constants.js'

const message = useMessage()
const { t } = useI18n()
const dialog = useDialog()
const route = useRoute()

const DeviceNode = defineComponent({
  props: { data: Object },
  setup(props) {
    return () => h('div', {
      style: {
        padding: '12px 16px', borderRadius: '8px', background: '#fff',
        border: `2px solid ${protocolColors[props.data?.protocol] || '#d9d9d9'}`,
        minWidth: '160px', boxShadow: '0 2px 8px rgba(0,0,0,0.1)', position: 'relative'
      }
    }, [
      h('div', { style: { fontWeight: 'bold', marginBottom: '4px', fontSize: '14px' } }, props.data?.label || 'Device'),
      h('div', { style: { fontSize: '12px', color: '#888' } }, props.data?.deviceId || ''),
      h(NTag, { size: 'tiny', type: 'info', style: { marginTop: '4px' } }, () => props.data?.protocol || ''),
      h('div', {
        style: { width: '8px', height: '8px', borderRadius: '50%', background: props.data?.online ? '#52c41a' : '#ff4d4f',
          position: 'absolute', top: '8px', right: '8px' }
      }),
      h('div', { style: { fontSize: '10px', color: '#999', marginTop: '4px' } },
        `${props.data?.pointCount || 0} ${t('common.pointCount')}`),
      // FIXED(社区反馈 2026-12-23): 设备自身加规则（状态机类，如 开机→执行中→完成）拖拽
      // 自环连线不可用 —— 节点上加"＋规则"按钮，点击直接弹出规则配置（源=目标=本设备）。
      h('a', {
        style: { fontSize: '11px', color: '#1677ff', cursor: 'pointer', marginTop: '4px', display: 'inline-block' },
        onClick: (e) => { e.stopPropagation(); openSelfRule(props.data?.deviceId) }
      }, `＋${t('scenarioEditor.addRule')}`),
      // FIXED: Vue Flow 计算连线坐标依赖 Handle，自定义节点没有连接桩时所有关联的边都不会渲染
      // FIXED(社区反馈 2026-12-23): 连接桩此前 opacity:0 + pointerEvents:none —— 用户在画布上
      // 拖不出规则线（社区用户问"这条规则线是怎么画出来的"）。改为显示连接桩（可拖拽连线）。
      h(Handle, { type: 'target', position: Position.Left }),
      h(Handle, { type: 'source', position: Position.Right }),
    ])
  }
})

const RuleEdge = defineComponent({
  props: { id: String, source: String, target: String, sourceX: Number, sourceY: Number, targetX: Number, targetY: Number, data: Object },
  setup(props) {
    // FIXED: 原实现只渲染了一个 HTML div（且没有画任何 SVG path），而 Vue Flow 的自定义边渲染在 SVG 内部，
    // HTML div 不会显示 —— 导致列表规则数 >0 但编辑器里看不到任何规则连线。
    const isSelfLoop = computed(() => props.source === props.target)
    const path = computed(() => {
      if (isSelfLoop.value) {
        // 自环规则（同设备触发同设备，demo 场景大量存在）：从右侧桩向上绕一个弧回到节点顶部，保证可见
        const sx = props.sourceX ?? 0, sy = props.sourceY ?? 0
        const tx = props.targetX ?? 0, ty = props.targetY ?? 0
        return `M ${sx},${sy} C ${sx + 80},${sy - 90} ${tx - 100},${ty - 120} ${tx},${ty - 24}`
      }
      return getBezierPath({
        sourceX: props.sourceX ?? 0, sourceY: props.sourceY ?? 0,
        targetX: props.targetX ?? 0, targetY: props.targetY ?? 0,
      })
    })
    const labelX = computed(() => {
      if (isSelfLoop.value) return ((props.sourceX ?? 0) + (props.targetX ?? 0)) / 2
      return (props.sourceX + props.targetX) / 2
    })
    const labelY = computed(() => {
      if (isSelfLoop.value) return Math.min(props.sourceY ?? 0, props.targetY ?? 0) - 60
      return (props.sourceY + props.targetY) / 2
    })
    return () => [
      h(BaseEdge, { id: props.id, path: path.value, style: { stroke: '#722ed1', strokeWidth: 2 } }),
      h(EdgeLabelRenderer, () => h('div', {
        style: {
          position: 'absolute', transform: `translate(-50%, -50%) translate(${labelX.value}px, ${labelY.value}px)`,
          background: '#fff', padding: '2px 6px', borderRadius: '4px', fontSize: '10px',
          border: '1px solid #d9d9d9', pointerEvents: 'all', whiteSpace: 'nowrap',
          boxShadow: '0 1px 4px rgba(0,0,0,0.12)', color: '#722ed1',
        }
      }, props.data?.label || 'rule')),
    ]
  }
})

const { addEdges, onConnect: vfOnConnect } = useVueFlow()

const nodes = ref([])
const edges = ref([])
const scenarios = ref([])
const selectedScenario = ref(null)
const showAddDeviceModal = ref(false)
const showRuleModal = ref(false)
const showPointsModal = ref(false)
const saving = ref(false)
const scenarioLoading = ref(false)
const hasUnsavedChanges = ref(false)
const editingEdgeId = ref(null)
const devices = ref([])
const templates = ref([])
const protocols = ref([])
const editingDevice = ref({})
const editingPoints = ref([])

const addingNode = ref(false)  // FIXED: loading state to prevent double-click on confirmAddNode
const newNode = ref({ deviceId: '', deviceName: '', protocol: 'modbus_tcp', templateId: null })
const newRule = ref({ name: '', ruleType: 'threshold', sourcePoint: 'value', operator: '>', threshold: 0, targetPoint: 'alarm', targetValue: 'true', actionType: 'set', cooldown: 0 })  // FIXED-P1: 添加actionType
const pendingConnection = ref(null)

const scenarioOptions = computed(() => scenarios.value.map(s => ({ label: s.name, value: s.id })))
const protocolTypeOptions = computed(() => protocols.value.map(p => ({ label: p.display_name, value: p.name })))
const templateOptions = computed(() => {
  const list = newNode.value.protocol
    ? templates.value.filter(tmpl => tmpl.protocol === newNode.value.protocol)
    : templates.value
  return list.map(tmpl => ({ label: `${tmpl.name} (${tmpl.protocol})`, value: tmpl.id }))
})
const operatorOptions = computed(() => [
  { label: t('scenarioEditor.greaterThan'), value: '>' },
  { label: t('scenarioEditor.greaterEqual'), value: '>=' },
  { label: t('scenarioEditor.lessThan'), value: '<' },
  { label: t('scenarioEditor.lessEqual'), value: '<=' },
  { label: t('scenarioEditor.equal'), value: '==' },
  { label: t('scenarioEditor.notEqual'), value: '!=' },
  { label: t('scenarioEditor.opChanged'), value: 'changed' },  // v1.22.4: 值变化触发（边沿）
])
const logicOptions = computed(() => [
  { label: t('scenarioEditor.logicAnd'), value: 'and' },
  { label: t('scenarioEditor.logicOr'), value: 'or' },
])
const ruleTypeOptions = computed(() => [
  { label: t('scenarioEditor.thresholdTrigger'), value: 'threshold' },
  { label: t('scenarioEditor.valueChangeTrigger'), value: 'value_change' },
  { label: t('scenarioEditor.timerTrigger'), value: 'timer' },
  { label: t('scenarioEditor.scriptTrigger'), value: 'script' },
  { label: t('scenarioEditor.collabTrigger'), value: 'collaboration' },  // FIXED(社区案例): 协同规则此前只能在 JSON 里配，UI 配不出
])

const actionTypeOptions = computed(() => [  // FIXED-P1: 动作类型选项
  { label: t('scenarioEditor.actionSet'), value: 'set' },
  { label: t('scenarioEditor.actionToggle'), value: 'toggle' },
  { label: t('scenarioEditor.actionIncrement'), value: 'increment' },
  { label: t('scenarioEditor.actionDecrement'), value: 'decrement' },
  { label: t('scenarioEditor.actionExpression'), value: 'expression' },  // v1.21.0: 表达式联动
])

const pointEditColumns = computed(() => [
  { title: t('common.name'), key: 'name', width: 120, render: (row, idx) => h(NInput, { value: row.name, size: 'tiny', onUpdateValue: v => { editingPoints.value[idx].name = v } }) },
  { title: t('common.address'), key: 'address', width: 80, render: (row, idx) => h(NInput, { value: row.address, size: 'tiny', onUpdateValue: v => { editingPoints.value[idx].address = v } }) },
  { title: t('common.dataType'), key: 'data_type', width: 100, render: (row, idx) => h(NSelect, { value: row.data_type, size: 'tiny', options: i18nDataTypeOptions.value, onUpdateValue: v => { editingPoints.value[idx].data_type = v } }) },
  { title: t('common.generator'), key: 'generator_type', width: 100, render: (row, idx) => h(NSelect, { value: row.generator_type, size: 'tiny', options: i18nGeneratorOptions.value, onUpdateValue: v => { editingPoints.value[idx].generator_type = v } }) },
  { title: t('common.genInterval'), key: 'gen_interval', width: 100, render: (row, idx) => h(NInputNumber, { value: row.gen_interval ?? 0, size: 'tiny', min: 0, step: 0.1, placeholder: '0', onUpdateValue: v => { editingPoints.value[idx].gen_interval = v ?? 0 } }) },
  { title: t('common.minValue'), key: 'min_value', width: 80, render: (row, idx) => h(NInputNumber, { value: row.min_value, size: 'tiny', onUpdateValue: v => { editingPoints.value[idx].min_value = v } }) },
  { title: t('common.maxValue'), key: 'max_value', width: 80, render: (row, idx) => h(NInputNumber, { value: row.max_value, size: 'tiny', onUpdateValue: v => { editingPoints.value[idx].max_value = v } }) },
  { title: t('common.action'), key: 'actions', width: 60, render: (row, idx) => h(NButton, { size: 'tiny', type: 'error', onClick: () => editingPoints.value.splice(idx, 1) }, () => t('common.delete')) },
])

const i18nDataTypeOptions = computed(() => dataTypeOptions.map(o => ({ ...o, label: t(o.label) })))  // FIXED: 通过t()解析i18n key
const i18nGeneratorOptions = computed(() => generatorTypeOptions.map(o => ({ ...o, label: t(o.label) })))  // FIXED: 通过t()解析i18n key
const generatorOptions = i18nGeneratorOptions

function onConnect(params) {
  pendingConnection.value = params
  ruleEdgeCtx.value = { source: params.source, target: params.target }
  editingEdgeId.value = null
  newRule.value = { name: '', ruleType: 'threshold', sourcePoint: 'value', operator: '>', threshold: 0, targetPoint: 'alarm', targetValue: 'true', expression: '', cooldown: 0, conditions: [{ operator: '>', value: 0 }], logic: 'and' }
  showRuleModal.value = true
}

// FIXED(社区反馈 2026-12-23): 设备自身加规则（状态机类）——自环连线拖拽不可用，
// 提供按钮入口：源=目标=本设备，直接弹出规则配置。
function openSelfRule(deviceId) {
  // FIXED(社区反馈 2026-12-23): 此前只按 node-${deviceId} 找节点，画布上"添加设备"创建的
  // 节点 id 是时间戳（node-${Date.now()}）——查找失败静默返回，按钮点了没反应，用户被迫
  // 双击已有规则线改配置（走编辑覆盖路径），导致第一条规则被"顶掉"。改为按 deviceId 兜底查找。
  const flowId = nodes.value.find(n => n.data?.deviceId === deviceId)?.id
    || `node-${deviceId}`
  if (!nodes.value.find(n => n.id === flowId)) return
  editingEdgeId.value = null
  pendingConnection.value = { source: flowId, target: flowId }
  ruleEdgeCtx.value = { source: flowId, target: flowId }
  newRule.value = { name: '', ruleType: 'collaboration', sourcePoint: '', operator: '==', threshold: 1, targetPoint: '', targetValue: 'true', expression: '', cooldown: 0, conditions: [{ operator: '==', value: 1 }], logic: 'and' }
  showRuleModal.value = true
}

// 规则弹窗的源/目标测点下拉选项：取连线两端设备节点的点位列表
const ruleEdgeCtx = ref({ source: '', target: '' })
function nodePointOptions(flowId) {
  const node = nodes.value.find(n => n.id === flowId)
  return (node?.data?.points || [])
    .filter(p => p.name)
    .map(p => ({ label: `${p.name} (${p.address ?? ''})`, value: p.name }))
}
const sourcePointOptions = computed(() => nodePointOptions(ruleEdgeCtx.value.source))
const targetPointOptions = computed(() => nodePointOptions(ruleEdgeCtx.value.target))

function onNodeDoubleClick({ node }) {
  const deviceData = node.data || {}
  editingDevice.value = { nodeId: node.id, label: deviceData.label, deviceId: deviceData.deviceId }
  editingPoints.value = (deviceData.points || [{ name: 'value', address: '0', data_type: 'float32', generator_type: 'random', gen_interval: 0, min_value: 0, max_value: 100 }]).map(p => ({ gen_interval: 0, ...p }))
  showPointsModal.value = true
}

function onEdgeDoubleClick({ edge }) {
  const rule = edge.data?.rule || {}
  editingEdgeId.value = edge.id
  ruleEdgeCtx.value = { source: edge.source, target: edge.target }
  const condition = rule.condition || {}
  // FIXED(社区反馈 2026-12-23): 编辑已有规则时恢复完整字段（多条件/逻辑/动作类型/表达式此前会丢失）
  const conds = Array.isArray(condition.conditions) && condition.conditions.length
    ? condition.conditions.map(c => ({ operator: c.operator || '>', value: c.value ?? 0 }))
    : [{ operator: condition.operator || rule.operator || '>', value: condition.value ?? rule.threshold ?? 0 }]
  newRule.value = {
    name: rule.name || edge.data?.label || '',
    ruleType: rule.rule_type || rule.ruleType || 'threshold',
    sourcePoint: rule.source_point || rule.sourcePoint || 'value',
    operator: condition.operator || rule.operator || '>',
    threshold: condition.value ?? rule.threshold ?? 0,
    targetPoint: rule.target_point || rule.targetPoint || 'alarm',
    targetValue: rule.target_value ?? rule.targetValue ?? 'true',
    actionType: rule.action_type || rule.actionType || 'set',
    expression: rule.expression || rule.value || '',
    cooldown: condition.cooldown ?? rule.cooldown ?? 0,
    conditions: conds,
    logic: condition.logic || 'and',
  }
  showRuleModal.value = true
}

// ---------------------------------------------------------------------------
// FIXED(社区反馈 2026-12-23): 规则列表 —— 两条连线重叠时画布上点不到下层规则，
// 列表可独立编辑/删除每条规则（不受重叠影响）
// ---------------------------------------------------------------------------
const rulesList = computed(() => edges.value
  .filter(e => e.type === 'rule' && e.data?.rule)
  .map(e => ({
    id: e.id,
    name: e.data.rule.name || e.data.label || '-',
    path: `${nodeLabel(e.source)} → ${nodeLabel(e.target)}`,
  })))
function nodeLabel(flowId) {
  return nodes.value.find(n => n.id === flowId)?.data?.label || flowId
}
function editRuleFromList(edgeId) {
  const edge = edges.value.find(e => e.id === edgeId)
  if (edge) onEdgeDoubleClick({ edge })
}
function deleteRuleEdge(edgeId) {
  const idx = edges.value.findIndex(e => e.id === edgeId)
  if (idx !== -1) {
    edges.value.splice(idx, 1)
    hasUnsavedChanges.value = true
    message.success(t('scenarioEditor.ruleDeleted'))
  }
}
function deleteEditingRule() {
  if (editingEdgeId.value) deleteRuleEdge(editingEdgeId.value)
  editingEdgeId.value = null
  showRuleModal.value = false
  pendingConnection.value = null
}
const ruleListColumns = computed(() => [
  { title: t('scenarioEditor.ruleName'), key: 'name', ellipsis: { tooltip: true } },
  { title: t('scenarioEditor.rulePath'), key: 'path', width: 260, ellipsis: { tooltip: true } },
  {
    title: t('common.action'), key: 'actions', width: 130,
    render: (row) => h('div', { style: 'display:flex;gap:6px' }, [
      h(NButton, { size: 'tiny', onClick: () => editRuleFromList(row.id) }, () => t('common.edit')),
      h(NButton, { size: 'tiny', type: 'error', onClick: () => deleteRuleEdge(row.id) }, () => t('common.delete')),
    ]),
  },
])

function addPoint() {
  editingPoints.value.push({ name: '', address: String(editingPoints.value.length), data_type: 'float32', generator_type: 'random', gen_interval: 0, min_value: 0, max_value: 100 })
}

function savePoints() {
  const node = nodes.value.find(n => n.id === editingDevice.value.nodeId)
  if (node) {
    node.data.points = [...editingPoints.value]
    node.data.pointCount = editingPoints.value.length
  }
  showPointsModal.value = false
  hasUnsavedChanges.value = true
  message.success(t('scenarioEditor.pointsUpdated'))
}

function confirmRule() {
  if (!newRule.value.name?.trim()) { message.warning(t('scenarioEditor.ruleNameRequired') || 'Rule name is required'); return }  // FIXED: validate empty rule name
  if (!newRule.value.sourcePoint?.trim()) { message.warning(t('scenarioEditor.sourcePointRequired') || 'Source point is required'); return }  // FIXED: validate empty source point
  if (!newRule.value.conditions?.length) { message.warning(t('scenarioEditor.conditionRequired') || 'Condition is required'); return }
  // 同步首行条件到 operator/threshold（保存映射与标签使用）
  newRule.value.operator = newRule.value.conditions[0].operator
  newRule.value.threshold = newRule.value.conditions[0].value
  const condLabel = newRule.value.conditions.map(c => `${c.operator} ${c.value}`).join(newRule.value.logic === 'or' ? ' 或 ' : ' 且 ')
  const ruleLabel = `${newRule.value.name}: ${newRule.value.sourcePoint} ${condLabel}`
  if (editingEdgeId.value) {
    const edge = edges.value.find(e => e.id === editingEdgeId.value)
    if (edge) {
      edge.data = {
        ...edge.data,
        label: ruleLabel,
        rule: { ...newRule.value },
      }
    }
    editingEdgeId.value = null
    showRuleModal.value = false
    pendingConnection.value = null
    hasUnsavedChanges.value = true
    // FIXED(社区反馈 2026-12-23): 编辑已有规则后提示"已添加"，用户误以为新增了一条，
    // 实际是覆盖原规则（"第一条规则被第二条顶下去"的体感来源）——编辑路径单独提示
    message.success(t('scenarioEditor.ruleUpdated'))
    return
  } else if (pendingConnection.value) {
    // FIXED(社区反馈 2026-12-23): 自环规则（设备自身加规则）经 addEdges 不可靠，
    // 统一直接推入 edges（与 loadScenario 一致，RuleEdge 已支持自环渲染）。
    edges.value.push({
      id: `edge-${Date.now()}-${Math.floor(Math.random() * 1000)}`,
      ...pendingConnection.value,
      type: 'rule',
      data: {
        label: ruleLabel,
        rule: { ...newRule.value },
      },
      animated: true,
    })
  }
  showRuleModal.value = false
  pendingConnection.value = null
  hasUnsavedChanges.value = true
  message.success(t('scenarioEditor.ruleAdded'))
}

function addDeviceNode() {
  showAddDeviceModal.value = true
}

async function confirmAddNode() {
  if (addingNode.value) return  // FIXED: prevent double-click
  if (!newNode.value.deviceId?.trim()) { message.warning(t('scenarioEditor.deviceIdRequired')); return }
  if (!newNode.value.deviceName?.trim()) { message.warning(t('scenarioEditor.deviceNameRequired')); return }
  addingNode.value = true  // FIXED: set loading state
  try {
  // FIXED(社区反馈 2026-12-23): 节点 id 此前用 node-${Date.now()}（时间戳），而规则保存时
  // e.source.replace('node-','') 会把时间戳存成 source_device_id —— 重新加载时该规则因
  // 引用不存在的设备被"孤儿规则过滤"静默丢弃（用户反馈"第一条规则被第二条顶下去了"）。
  // 统一为 node-${deviceId}，与 loadScenario / openSelfRule 的查找逻辑一致。
  const devId = newNode.value.deviceId.trim()
  if (nodes.value.some(n => n.data?.deviceId === devId)) {
    message.warning(t('scenarioEditor.deviceExistsOnCanvas') || 'Device already on canvas')
    addingNode.value = false
    return
  }
  const id = `node-${devId}`
  const x = 100 + Math.random() * 400
  const y = 100 + Math.random() * 300
  let points = [{ name: 'value', address: '0', data_type: 'float32', generator_type: 'random', gen_interval: 0, min_value: 0, max_value: 100 }]
  if (newNode.value.templateId) {
    try {
      const tmplRes = await api.getTemplate(newNode.value.templateId)
      points = tmplRes.points || points
    } catch (e) { message.warning(t('scenarioEditor.templateLoadFailed')) }
  }
  nodes.value.push({
    id, type: 'device', position: { x, y },
    data: {
      label: newNode.value.deviceName, deviceId: newNode.value.deviceId,
      protocol: newNode.value.protocol, online: false, points, pointCount: points.length
    }
  })
  showAddDeviceModal.value = false
  newNode.value = { deviceId: '', deviceName: '', protocol: 'modbus_tcp', templateId: null }
  hasUnsavedChanges.value = true
  message.success(t('scenarioEditor.deviceNodeAdded'))
  } finally { addingNode.value = false }  // FIXED: reset loading state
}

async function loadScenario(scenarioId) {
  try {
    const results = await Promise.allSettled([
      api.getScenario(scenarioId),
      api.getDevices(),
    ])
    const scenario = results[0].status === 'fulfilled' ? results[0].value : null
    const allDevices = results[1].status === 'fulfilled' ? (results[1].value || []) : []
    if (results[0].status === 'rejected') {
      message.error(t('scenarioEditor.loadScenarioFailed'))
      return
    }
    if (results[1].status === 'rejected') {
      message.warning(t('scenarioEditor.devicesLoadFailed'))
    }
    const deviceMap = {}
    for (const d of allDevices) {
      deviceMap[d.id] = d.status === 'online' || d.status === 'running'
    }
    nodes.value = (scenario.devices || []).map((d, i) => ({
      id: `node-${d.id}`, type: 'device',
      position: d.position || { x: 100 + (i % 3) * 250, y: 100 + Math.floor(i / 3) * 150 },
      data: {
        label: d.name, deviceId: d.id, protocol: d.protocol,
        online: deviceMap[d.id] || false, points: d.points || [], pointCount: (d.points || []).length
      }
    }))
    // FIXED: 后端返回 snake_case 字段，编辑器内部用 camelCase；此处归一化补齐，
    // 否则"加载→直接保存"会把 rule_type/source_point 等退化成默认值
    const normalizeRule = (rule) => ({
      ...rule,
      ruleType: rule.ruleType || rule.rule_type || 'threshold',
      sourcePoint: rule.sourcePoint || rule.source_point || 'value',
      // FIXED(社区反馈 2026-12-24): collaboration 规则的目标可藏在 actions[0]（多动作链无顶层
      // target_device_id）——不兜底时 targetPoint 退化成 'alarm'，编辑保存会写坏规则
      targetPoint: rule.targetPoint || rule.target_point || rule.actions?.[0]?.target_point || 'alarm',
      targetValue: rule.targetValue ?? rule.target_value ?? rule.actions?.[0]?.value ?? 'true',
      operator: rule.operator || rule.condition?.operator || '>',
      threshold: rule.threshold ?? rule.condition?.value ?? 0,
      cooldown: rule.cooldown ?? rule.condition?.cooldown ?? 0,
      actionType: rule.actionType || rule.condition?.action || rule.actions?.[0]?.action_type || 'set',
      expression: rule.expression ?? rule.actions?.find(a => a.action_type === 'expression')?.value ?? '',
      conditions: rule.condition?.conditions?.length ? rule.condition.conditions
        : [{ operator: rule.condition?.operator || '>', value: rule.condition?.value ?? 0 }],
      logic: rule.condition?.logic || 'and',
    })
    const deviceIds = new Set((scenario.devices || []).map(d => d.id))
    const orphanRules = []
    edges.value = (scenario.rules || []).map((rule, i) => {
      // FIXED(社区反馈 2026-12-24): collaboration 规则（如 demo-dosing 的"比例投加"表达式
      // 规则、"停泵并归零"多动作规则）没有顶层 target_device_id，目标在 actions[0] 里——
      // 此前拼出 node-undefined 被孤儿过滤静默丢弃，画布规则数 < 后端规则数。
      const tgtId = rule.target_device_id || rule.actions?.[0]?.target_device_id || ''
      return {
      id: `edge-${i}`, source: `node-${rule.source_device_id}`, target: `node-${tgtId}`,
      type: 'rule', data: { label: rule.name || `Rule ${i}`, rule: normalizeRule(rule) },
      animated: true,
    }}).filter(e => {
      // 规则引用的设备不在场景里（如设备被删）时，Vue Flow 找不到节点同样不渲染，主动提示避免"规则数对不上"
      const srcOk = deviceIds.has(e.source.replace('node-', ''))
      const tgtOk = deviceIds.has(e.target.replace('node-', ''))
      if (!srcOk || !tgtOk) {
        orphanRules.push(e.data.label)
        return false
      }
      return true
    })
    if (orphanRules.length) {
      message.warning(t('scenarioEditor.orphanRulesSkipped', { count: orphanRules.length, names: orphanRules.join('、') }))
    }
  } catch (e) {
    message.error(t('scenarioEditor.loadScenarioFailed') + ': ' + (e.response?.data?.detail || e.message))
  }
}

async function saveScenarioLayout() {
  if (!selectedScenario.value) {
    message.warning(t('scenarioEditor.selectScenarioFirst'))
    return
  }
  saving.value = true
  try {
    const deviceConfigs = nodes.value.filter(n => n.data && n.data.deviceId).map(n => ({  // FIXED: 过滤无data或deviceId的节点
      id: n.data.deviceId, name: n.data.label || n.data.deviceId, protocol: n.data.protocol || 'modbus',
      points: (n.data.points || []).map(p => ({
        name: p.name, address: p.address ?? '0',
        data_type: p.data_type || 'float32', unit: p.unit || '',
        description: p.description || '', access: p.access || 'rw',
        generator_type: p.generator_type || 'random',
        generator_config: p.generator_config || {},
        min_value: p.min_value ?? null, max_value: p.max_value ?? null,
        fixed_value: p.fixed_value ?? null,
      })),
      protocol_config: n.data.protocol_config || {},
      position: n.position,
    }))
    const rules = edges.value.filter(e => e.source && e.target).map(e => {  // FIXED: 过滤无source/target的边
      const r = e.data?.rule || {}
      const base = {
        id: e.id, name: r.name || e.data?.label || 'Rule',
        source_device_id: e.source.replace('node-', '') || '',
        source_point: r.sourcePoint || 'value',
        target_device_id: e.target?.replace('node-', '') || '',
        target_point: r.targetPoint || 'alarm',
        enabled: true,
      }
      // FIXED(社区案例): expression 动作必须走协同引擎（scenario 引擎不支持表达式），
      // 存为 rule_type=collaboration + actions 数组；协同规则统一走 actions 链。
      // operator=changed（值变化触发）同样只有协同引擎支持，强制路由。
      if (r.ruleType === 'collaboration' || r.actionType === 'expression' || r.operator === 'changed') {
        const actionValue = r.actionType === 'expression' ? (r.expression || 'value') : (r.targetValue || 'true')
        const cond = { operator: r.operator || '>', value: r.threshold || 0 }
        if (r.conditions?.length > 1 && r.conditions[0].operator !== 'changed') {
          cond.conditions = r.conditions; cond.logic = r.logic || 'and'
        }
        // FIXED(社区反馈 2026-12-24): 多动作链规则（如"停泵并归零频率"双动作）加载时
        // actions 随 normalizeRule 保留在 r.actions——保存时原样带回，避免被折叠成单动作。
        // （规则弹窗编辑动作仍是单动作语义，多动作链编辑 UI 属于后续迭代）
        const actions = Array.isArray(r.actions) && r.actions.length > 1
          ? r.actions
          : [{
              target_device_id: base.target_device_id,
              target_point: base.target_point,
              action_type: r.actionType || 'set',
              value: actionValue,
            }]
        return {
          ...base,
          rule_type: 'collaboration',
          condition: cond,
          actions,
          cooldown: r.cooldown || 0,
        }
      }
      const legacyCond = { operator: r.operator || '>', value: r.threshold || 0 }
      if (r.conditions?.length > 1) {
        legacyCond.conditions = r.conditions; legacyCond.logic = r.logic || 'and'
      }
      return {
        ...base,
        rule_type: r.ruleType || 'threshold',
        target_value: r.targetValue || 'true',
        condition: {
          operator: r.operator || '>',
          value: r.threshold || 0,
          cooldown: r.cooldown || 0,
          action: r.actionType || 'set',  // FIXED-P1: 传递动作类型到后端
        },
      }
    }).filter(r => r.source_device_id && r.target_device_id)

    const failedDevices = []
    for (const dc of deviceConfigs) {
      if (!dc.id) continue
      try {
        await api.createDevice({
          id: dc.id, name: dc.name, protocol: dc.protocol,
          points: dc.points, protocol_config: dc.protocol_config,
        })
        try { await api.startDevice(dc.id) } catch (e) { failedDevices.push(dc.name || dc.id); message.warning(t('scenarioEditor.deviceStartFailed', { name: dc.name || dc.id }) + ': ' + (e.response?.data?.detail || e.message)) }
      } catch (e) {
        const status = e.response?.status
        const detail = typeof e.response?.data?.detail === 'string' ? e.response.data.detail : JSON.stringify(e.response?.data?.detail || '')
        if (status === 400 && (detail.includes('already exists') || detail.includes('ALREADY_EXISTS') || e.response?.data?.error_code === 'ALREADY_EXISTS')) {
          try {
            await api.updateDevice(dc.id, {
              id: dc.id, name: dc.name, protocol: dc.protocol,
              points: dc.points, protocol_config: dc.protocol_config,
            })
            try { await api.startDevice(dc.id) } catch (e2) { failedDevices.push(dc.name || dc.id); message.warning(t('scenarioEditor.deviceStartFailed', { name: dc.name || dc.id }) + ': ' + (e2.response?.data?.detail || e2.message)) }
          } catch (e2) {
            failedDevices.push(dc.name || dc.id)
            message.warning(t('scenarioEditor.deviceUpdateFailed', { name: dc.name || dc.id }) + ': ' + (e2.response?.data?.detail || e2.message))
          }
        } else {
          failedDevices.push(dc.name || dc.id)
          message.warning(t('scenarioEditor.deviceCreateFailed', { name: dc.name || dc.id }) + ': ' + (e.response?.data?.detail || e.message))
        }
      }
    }

    const currentScenario = scenarios.value.find(s => s.id === selectedScenario.value)
    await api.updateScenario(selectedScenario.value, {
      id: selectedScenario.value,
      name: currentScenario?.name || '',
      description: currentScenario?.description || '',
      devices: deviceConfigs, rules,
    })
    if (failedDevices.length > 0) {
      message.warning(t('scenarioEditor.savePartialFailed', { count: failedDevices.length }))
    } else {
      message.success(t('scenarioEditor.saveSuccess'))
    }
    hasUnsavedChanges.value = false
  } catch (e) {
    message.error(t('scenarioEditor.saveFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally {
    saving.value = false
  }
}

async function startScenario() {
  if (!selectedScenario.value) return
  dialog.warning({
    title: t('scenarioEditor.confirmStart'),
    content: t('scenarioEditor.confirmStartDesc'),
    positiveText: t('common.start'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      scenarioLoading.value = true
      try {
        await api.startScenario(selectedScenario.value)
        message.success(t('scenarioEditor.scenarioStarted'))
        await loadScenario(selectedScenario.value)
      } catch (e) {
        message.error(t('scenarioEditor.startFailed') + ': ' + (e.response?.data?.detail || e.message))
      } finally {
        scenarioLoading.value = false
      }
    }
  })
}

async function stopScenario() {
  if (!selectedScenario.value) return
  dialog.warning({
    title: t('scenarioEditor.confirmStop'),
    content: t('scenarioEditor.confirmStopDesc'),
    positiveText: t('common.stop'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      scenarioLoading.value = true
      try {
        await api.stopScenario(selectedScenario.value)
        message.success(t('scenarioEditor.scenarioStopped'))
        await loadScenario(selectedScenario.value)
      } catch (e) {
        message.error(t('scenarioEditor.stopFailed') + ': ' + (e.response?.data?.detail || e.message))
      } finally {
        scenarioLoading.value = false
      }
    }
  })
}

async function loadData() {
  try {
    const results = await Promise.allSettled([
      api.getScenarios(), api.getTemplates(), api.getProtocols()
    ])
    scenarios.value = results[0].status === 'fulfilled' ? (results[0].value || []) : []
    templates.value = results[1].status === 'fulfilled' ? (results[1].value || []) : []
    protocols.value = results[2].status === 'fulfilled' ? (results[2].value || []) : []
    const failedIdx = results.map((r, i) => r.status === 'rejected' ? i : -1).filter(i => i >= 0)
    if (failedIdx.length > 0) {
      const names = [t('scenarios.title'), t('templates.title'), t('protocols.title')]
      message.warning(t('scenarioEditor.partialLoadFailed') + ': ' + failedIdx.map(i => names[i]).join(t('common.listSeparator')))
    }
    const scenarioId = route.params.id
    if (scenarioId) {
      selectedScenario.value = scenarioId
      await loadScenario(scenarioId)
    }
  } catch (e) {
    message.error(t('scenarioEditor.loadDataFailed') + ': ' + (e.response?.data?.detail || e.message))
  }
}

onMounted(loadData)

onBeforeRouteLeave((_to, _from, next) => {
  if (hasUnsavedChanges.value) {
    dialog.warning({
      title: t('scenarioEditor.unsavedChanges'),
      content: t('scenarioEditor.unsavedChangesDesc'),
      positiveText: t('scenarioEditor.leave'),
      negativeText: t('scenarioEditor.stay'),
      maskClosable: false,
      onPositiveClick: () => next(),
      onNegativeClick: () => next(false),
    })
  } else {
    next()
  }
})

function handleBeforeUnload(e) {
  if (hasUnsavedChanges.value) {
    e.preventDefault()
    e.returnValue = ''
  }
}

onMounted(() => window.addEventListener('beforeunload', handleBeforeUnload))
onBeforeUnmount(() => window.removeEventListener('beforeunload', handleBeforeUnload))
</script>
