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
        <!-- v1.23.0: 联动模板库入口（P0）——选模板填参数一键生成联动规则 -->
        <n-button type="info" ghost @click="openTemplateGallery">{{ t('scenarioEditor.linkageTemplates') }}</n-button>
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

    <n-modal v-model:show="showRuleModal" preset="card" :title="t('scenarioEditor.configureRule')" style="width: 580px">
      <n-form :model="newRule" label-placement="left" label-width="80">
        <!-- v1.23.0 P3: 一句话生成规则草稿（解析后可再手动微调） -->
        <n-form-item :label="t('scenarioEditor.oneSentence')">
          <div style="width:100%">
            <div style="display:flex; gap:6px">
              <n-input v-model:value="ruleSentence" size="small" clearable
                       :placeholder="t('scenarioEditor.oneSentencePlaceholder')" @keyup.enter="applyOneSentence" />
              <n-button size="small" type="primary" ghost @click="applyOneSentence">{{ t('scenarioEditor.oneSentenceApply') }}</n-button>
            </div>
          </div>
        </n-form-item>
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
        <!-- 简化：防抖/冷却属于进阶微调，默认折叠，新手只填规则主体即可 -->
        <n-collapse style="margin-bottom: 12px">
          <n-collapse-item :title="t('common.advancedOptions')" name="rule-advanced">
            <!-- v1.23.0 P1.5: 工业防抖语义（联动模板自动预填，也可手动微调；仅协同引擎支持） -->
            <n-form-item :label="t('scenarioEditor.debounceLabel')">
              <div style="display:flex; gap:6px; align-items:center; flex-wrap:wrap">
                <n-input-number v-model:value="newRule.hysteresis" :min="0" :step="0.1" size="small" style="width: 110px" />
                <span style="font-size:12px;color:#888">{{ t('scenarioEditor.hysteresisLabel') }}</span>
                <n-input-number v-model:value="newRule.confirmSeconds" :min="0" :step="1" size="small" style="width: 110px" />
                <span style="font-size:12px;color:#888">{{ t('scenarioEditor.confirmLabel') }}</span>
              </div>
            </n-form-item>
            <n-form-item :label="t('scenarioEditor.cooldown')">
              <n-input-number v-model:value="newRule.cooldown" :min="0" style="width: 120px" />
            </n-form-item>
          </n-collapse-item>
        </n-collapse>
        <!-- v1.23.0 P1: 动作链编辑 —— 每个动作一张卡片（目标测点/动作类型/值或表达式/延迟），
             支持多动作链（如"停泵并归零频率"），保存为 collaboration actions 数组 -->
        <n-form-item :label="t('scenarioEditor.actionsChain')">
          <div style="width: 100%">
            <n-card v-for="(a, i) in newRule.actions" :key="i" size="small" style="margin-bottom: 6px">
              <div style="display:flex; flex-direction:column; gap:6px">
                <div style="display:flex; gap:6px; align-items:center">
                  <n-select v-model:value="a.targetPoint" :options="targetPointOptions" filterable tag size="small" style="flex:1"
                            :placeholder="t('scenarioEditor.targetPointPlaceholder')" />
                  <n-select v-model:value="a.actionType" :options="actionTypeOptions" size="small" style="width: 130px" />
                  <n-button v-if="newRule.actions.length > 1" size="tiny" type="error"
                            @click="newRule.actions.splice(i, 1)">{{ t('common.delete') }}</n-button>
                </div>
                <div style="display:flex; gap:6px; align-items:center">
                  <n-input v-if="a.actionType === 'expression'" v-model:value="a.value" type="textarea" :rows="2" size="small" style="flex:1"
                           placeholder="value * src('pump_stroke') / 100 * 3.6" />
                  <n-input v-else v-model:value="a.value" size="small" style="flex:1"
                           :placeholder="t('scenarioEditor.targetValuePlaceholder')" />
                  <span style="font-size:12px;color:#888;white-space:nowrap">{{ t('scenarioEditor.delaySeconds') }}</span>
                  <n-input-number v-model:value="a.delay" :min="0" :step="0.5" size="small" style="width: 90px" />
                </div>
              </div>
            </n-card>
            <n-button size="tiny" dashed @click="addAction">＋{{ t('scenarioEditor.addAction') }}</n-button>
            <n-alert v-if="newRule.actions.some(a => a.actionType === 'expression')" type="info" :bordered="false" style="margin-top:6px">
              <div style="font-size:12px;line-height:1.6">{{ t('scenarioEditor.expressionHint') }}</div>
            </n-alert>
          </div>
        </n-form-item>
      </n-form>
      <template #action>
        <n-space>
          <!-- FIXED(社区反馈 2026-12-23): 编辑已有规则时可直接删除（重叠连线选不中的兜底入口） -->
          <n-button v-if="editingEdgeId" type="error" @click="deleteEditingRule">{{ t('common.delete') }}</n-button>
          <!-- v1.23.0 P2: 把调好的规则存为自定义模板，下次直接套用 -->
          <n-button @click="saveRuleAsTemplate" :loading="savingTemplate">{{ t('scenarioEditor.saveAsTemplate') }}</n-button>
          <n-button @click="showRuleModal = false">{{ t('common.cancel') }}</n-button>
          <n-button type="primary" @click="confirmRule">{{ t('common.confirm') }}</n-button>
        </n-space>
      </template>
    </n-modal>

    <!-- v1.23.0 P0: 联动模板库 —— 参数化行业联动半成品，填几个参数直接生成可运行规则 -->
    <n-modal v-model:show="showTemplateModal" preset="card" :title="t('scenarioEditor.linkageTemplates')" style="width: 660px">
      <template v-if="!selectedTemplate">
        <div style="font-size:13px;color:#888;margin-bottom:10px">{{ t('scenarioEditor.linkageTemplatesDesc') }}</div>
        <div style="display:flex; gap:8px; flex-wrap:wrap; margin-bottom:10px">
          <n-button v-for="cat in templateCategories" :key="cat" size="small"
                    :type="activeTemplateCategory === cat ? 'primary' : 'default'"
                    @click="activeTemplateCategory = activeTemplateCategory === cat ? '' : cat">{{ cat }}</n-button>
        </div>
        <div style="display:grid; grid-template-columns: repeat(2, 1fr); gap: 10px; max-height: 400px; overflow: auto">
          <n-card v-for="tpl in filteredTemplates" :key="tpl.id" size="small" hoverable style="cursor:pointer"
                  @click="pickTemplate(tpl)">
            <div style="font-weight:600; font-size:14px">{{ tpl.name }}</div>
            <div style="font-size:12px; color:#888; margin-top:4px; line-height:1.5">{{ tpl.description }}</div>
            <n-tag size="tiny" style="margin-top:6px">{{ tpl.category }}</n-tag>
          </n-card>
          <div v-if="!filteredTemplates.length" style="grid-column: 1 / -1; color:#888; font-size:13px; text-align:center; padding: 20px 0">
            {{ t('scenarioEditor.noTemplates') }}
          </div>
        </div>
      </template>
      <template v-else>
        <div style="font-weight:600; font-size:15px; margin-bottom:4px">{{ selectedTemplate.name }}</div>
        <div style="font-size:12px; color:#888; margin-bottom:12px; line-height:1.6">{{ selectedTemplate.description }}</div>
        <n-form label-placement="left" label-width="120">
          <n-form-item :label="t('scenarioEditor.sourceDevice')">
            <n-select v-model:value="tplSourceDevice" :options="canvasDeviceOptions" filterable tag
                      :placeholder="t('scenarioEditor.sourceDevicePlaceholder')" />
          </n-form-item>
          <n-form-item :label="t('scenarioEditor.targetDevice')">
            <n-select v-model:value="tplTargetDevice" :options="canvasDeviceOptions" filterable tag clearable
                      :placeholder="t('scenarioEditor.targetDevicePlaceholder')" />
          </n-form-item>
          <n-form-item v-for="p in selectedTemplate.params" :key="p.key" :label="paramLabel(p)">
            <div style="width:100%">
              <n-input-number v-if="p.type === 'number'" v-model:value="templateParams[p.key]" style="width: 220px" />
              <n-select v-else-if="p.type === 'point'" v-model:value="templateParams[p.key]"
                        :options="templatePointOptions" filterable tag :placeholder="String(p.default ?? '')" />
              <n-input v-else v-model:value="templateParams[p.key]" :placeholder="String(p.default ?? '')" style="width: 220px" />
              <div v-if="paramHint(p)" style="font-size:12px;color:#888;margin-top:2px">{{ paramHint(p) }}</div>
            </div>
          </n-form-item>
        </n-form>
        <n-space style="margin-top: 6px">
          <n-button @click="selectedTemplate = null">{{ t('scenarioEditor.backToTemplates') }}</n-button>
          <n-button type="primary" :loading="tplApplying" @click="applyTemplateToCanvas">{{ t('scenarioEditor.applyTemplate') }}</n-button>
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
  NTag, NDataTable, NCard, NAlert, NCollapse, NCollapseItem, useMessage, useDialog
} from 'naive-ui'
import { useRoute, onBeforeRouteLeave } from 'vue-router'
import api from '../api.js'
import { useI18n } from '../i18n.js'
import { protocolColors, dataTypeOptions, generatorTypeOptions } from '../constants.js'

const message = useMessage()
const { t, locale } = useI18n()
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
// v1.23.0: 规则模型升级 —— actions 动作链（多动作）+ hysteresis 回差 + confirmSeconds 延时确认。
// actions[0] 与 targetPoint/targetValue/actionType/expression 保持同步（兼容旧字段与保存映射）。
const newRule = ref({ name: '', ruleType: 'threshold', sourcePoint: 'value', operator: '>', threshold: 0, targetPoint: 'alarm', targetValue: 'true', actionType: 'set', expression: '', cooldown: 0, hysteresis: 0, confirmSeconds: 0, conditions: [{ operator: '>', value: 0 }], logic: 'and', actions: [defaultAction()] })

function defaultAction() {
  return { targetPoint: '', actionType: 'set', value: 'true', delay: 0 }
}
function addAction() {
  newRule.value.actions.push(defaultAction())
}
function actionsFromLegacy(r) {
  // 从旧单动作字段构造动作链（编辑老规则时的兜底）
  const type = r.actionType || 'set'
  const value = type === 'expression' ? (r.expression || 'value') : String(r.targetValue ?? 'true')
  return [{ targetPoint: r.targetPoint || '', actionType: type, value, delay: 0 }]
}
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
  newRule.value = { name: '', ruleType: 'threshold', sourcePoint: 'value', operator: '>', threshold: 0, targetPoint: 'alarm', targetValue: 'true', actionType: 'set', expression: '', cooldown: 0, hysteresis: 0, confirmSeconds: 0, conditions: [{ operator: '>', value: 0 }], logic: 'and', actions: [defaultAction()] }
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
  newRule.value = { name: '', ruleType: 'collaboration', sourcePoint: '', operator: '==', threshold: 1, targetPoint: '', targetValue: 'true', actionType: 'set', expression: '', cooldown: 0, hysteresis: 0, confirmSeconds: 0, conditions: [{ operator: '==', value: 1 }], logic: 'and', actions: [defaultAction()] }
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
  const restored = {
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
    // v1.23.0: 防抖语义 + 动作链恢复（多动作规则此前只能整体保留不能编辑）
    hysteresis: condition.hysteresis ?? rule.hysteresis ?? 0,
    confirmSeconds: condition.confirm_seconds ?? rule.confirmSeconds ?? 0,
  }
  restored.actions = Array.isArray(rule.actions) && rule.actions.length
    ? rule.actions.map(a => ({
        targetPoint: a.target_point || a.targetPoint || '',
        actionType: a.action_type || a.actionType || 'set',
        value: (a.action_type || a.actionType) === 'expression' ? String(a.value ?? '') : String(a.value ?? ''),
        delay: a.delay || 0,
      }))
    : actionsFromLegacy(restored)
  newRule.value = restored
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

// ---------------------------------------------------------------------------
// v1.23.0 联动模板库（P0）+ 规则导出为模板（P2）+ 一句话生成规则草稿（P3）
// 目标：新用户选模板→填几个参数→直接得到可运行的联动规则，无需理解规则引擎字段。
// ---------------------------------------------------------------------------
const ruleTemplates = ref([])
const showTemplateModal = ref(false)
const activeTemplateCategory = ref('')
const selectedTemplate = ref(null)
const templateParams = ref({})
const tplSourceDevice = ref('')
const tplTargetDevice = ref('')
const tplApplying = ref(false)
const savingTemplate = ref(false)
const ruleSentence = ref('')

const templateCategories = computed(() => [...new Set(ruleTemplates.value.map(x => x.category).filter(Boolean))])
const filteredTemplates = computed(() => ruleTemplates.value
  .filter(x => !activeTemplateCategory.value || x.category === activeTemplateCategory.value))
const canvasDeviceOptions = computed(() => nodes.value
  .filter(n => n.data?.deviceId)
  .map(n => ({ label: n.data.label || n.data.deviceId, value: n.data.deviceId })))
// 模板测点参数：源/目标设备测点合并（同一参数可能指向任意一侧），tag 保留手输兜底
const templatePointOptions = computed(() => {
  const opts = []
  for (const devId of [tplSourceDevice.value, tplTargetDevice.value]) {
    if (!devId) continue
    const node = nodes.value.find(n => n.data?.deviceId === devId)
    for (const p of node?.data?.points || []) {
      if (p.name && !opts.some(o => o.value === p.name)) opts.push({ label: `${p.name} (${devId})`, value: p.name })
    }
  }
  return opts
})

function paramLabel(p) {
  const zh = locale.value?.startsWith('zh')
  return (zh ? (p.label_zh || p.label_en) : (p.label_en || p.label_zh)) || p.key
}
function paramHint(p) {
  const zh = locale.value?.startsWith('zh')
  return (zh ? (p.hint_zh || p.hint_en) : (p.hint_en || p.hint_zh)) || ''
}

async function openTemplateGallery() {
  showTemplateModal.value = true
  if (!ruleTemplates.value.length) {
    try {
      ruleTemplates.value = await api.listRuleTemplates()
    } catch (e) {
      message.warning(t('scenarioEditor.templateLoadFailed'))
    }
  }
}

function pickTemplate(tpl) {
  selectedTemplate.value = tpl
  const params = {}
  for (const p of tpl.params || []) params[p.key] = p.type === 'number' ? (p.default ?? 0) : (p.default ?? '')
  templateParams.value = params
  tplSourceDevice.value = ''
  tplTargetDevice.value = ''
}

async function ensureDeviceNode(deviceId) {
  if (!deviceId) return null
  const existing = nodes.value.find(n => n.data?.deviceId === deviceId)
  if (existing) return existing.id
  // 设备不在画布上：自动拉取并创建节点（模板生成的规则开箱可用，无需先手动添加设备）
  let points = []
  let label = deviceId
  let protocol = 'modbus_tcp'
  try {
    const dev = await api.getDevice(deviceId)
    points = dev.points || []
    label = dev.name || deviceId
    protocol = dev.protocol || protocol
  } catch (e) { /* 设备不存在仍创建占位节点，保存时后端会明确报错 */ }
  const id = `node-${deviceId}`
  nodes.value.push({
    id, type: 'device',
    position: { x: 100 + Math.random() * 400, y: 100 + Math.random() * 300 },
    data: { label, deviceId, protocol, online: true, points, pointCount: points.length },
  })
  return id
}

function condSummary(condition) {
  if (!condition) return ''
  if (Array.isArray(condition.conditions) && condition.conditions.length) {
    return condition.conditions.map(c => `${c.operator} ${c.value}`)
      .join(condition.logic === 'or' ? ' 或 ' : ' 且 ')
  }
  return `${condition.operator ?? ''} ${condition.value ?? ''}`.trim()
}

// 后端规则 dict（snake_case）→ 编辑器内存 rule（camelCase，含防抖语义与动作链）
function ruleFromBackend(r) {
  const cond = r.condition || {}
  const conds = Array.isArray(cond.conditions) && cond.conditions.length
    ? cond.conditions.map(c => ({ operator: c.operator || '>', value: c.value ?? 0 }))
    : [{ operator: cond.operator || '>', value: cond.value ?? 0 }]
  const actions = (r.actions || []).map(a => ({
    targetPoint: a.target_point || '',
    actionType: a.action_type || 'set',
    value: a.action_type === 'expression' ? String(a.value ?? '') : String(a.value ?? ''),
    delay: a.delay || 0,
  }))
  const first = actions[0] || {}
  return {
    name: r.name || '',
    ruleType: r.rule_type || 'collaboration',
    sourcePoint: r.source_point || '',
    targetPoint: first.targetPoint || r.target_point || '',
    targetValue: first.value ?? r.target_value ?? '',
    actionType: first.actionType || 'set',
    expression: (r.actions || []).find(a => a.action_type === 'expression')?.value ?? '',
    cooldown: r.cooldown || 0,
    conditions: conds,
    logic: cond.logic || 'and',
    hysteresis: cond.hysteresis ?? 0,
    confirmSeconds: cond.confirm_seconds ?? 0,
    actions: actions.length ? actions : actionsFromLegacy({
      targetPoint: first.targetPoint || r.target_point || '',
      actionType: first.actionType || 'set',
      expression: '',
      targetValue: first.value ?? r.target_value ?? '',
    }),
  }
}

async function applyTemplateToCanvas() {
  const tpl = selectedTemplate.value
  if (!tpl) return
  if (!tplSourceDevice.value) { message.warning(t('scenarioEditor.sourceDeviceRequired')); return }
  tplApplying.value = true
  try {
    const tgtId = tplTargetDevice.value || tplSourceDevice.value
    const devLabel = (id) => (canvasDeviceOptions.value.find(o => o.value === id) || {}).label || id
    const res = await api.applyRuleTemplate({
      template_id: tpl.id,
      params: templateParams.value,
      source_device_id: tplSourceDevice.value,
      target_device_id: tgtId,
      source_device_name: devLabel(tplSourceDevice.value),
      target_device_name: devLabel(tgtId),
    })
    const rules = res.rules || []
    if (!rules.length) { message.warning(t('scenarioEditor.templateApplyFailed')); return }
    const srcNodeId = await ensureDeviceNode(tplSourceDevice.value)
    const tgtNodeId = await ensureDeviceNode(tgtId)
    for (const r of rules) {
      edges.value.push({
        id: `edge-${Date.now()}-${Math.floor(Math.random() * 1000)}`,
        source: srcNodeId, target: tgtNodeId,
        type: 'rule',
        data: { label: `${r.name}: ${r.source_point} ${condSummary(r.condition)}`, rule: ruleFromBackend(r) },
        animated: true,
      })
    }
    hasUnsavedChanges.value = true
    showTemplateModal.value = false
    selectedTemplate.value = null
    message.success(t('scenarioEditor.templateApplied', { count: rules.length }))
  } catch (e) {
    message.error(t('scenarioEditor.templateApplyFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally {
    tplApplying.value = false
  }
}

// P2: 把调好的规则导出为自定义模板（设备 id 清空，套用时重选；阈值/动作值/冷却为可调参数）
async function saveRuleAsTemplate() {
  if (!newRule.value.name?.trim()) { message.warning(t('scenarioEditor.ruleNameRequired') || 'Rule name is required'); return }
  savingTemplate.value = true
  try {
    const src = (ruleEdgeCtx.value.source || '').replace('node-', '')
    const tgt = (ruleEdgeCtx.value.target || '').replace('node-', '') || src
    const actions = (newRule.value.actions?.length ? newRule.value.actions : actionsFromLegacy(newRule.value))
    const draft = { ...newRule.value, actions }
    const ruleDict = buildRuleDict(draft, `tpl-${Date.now()}`, src, tgt)
    await api.createRuleTemplate({ rule: ruleDict, name: newRule.value.name })
    ruleTemplates.value = await api.listRuleTemplates()
    message.success(t('scenarioEditor.templateSaved'))
  } catch (e) {
    message.error(t('scenarioEditor.templateSaveFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally {
    savingTemplate.value = false
  }
}

// P3: 一句话生成规则草稿（中文口语/英文关键字解析，解析结果回填表单供用户确认微调）
function applyOneSentence() {
  const s = (ruleSentence.value || '').trim()
  if (!s) return
  const parsed = []
  // 比较（区间 > 高于 > 低于 > 等于）
  const between = s.match(/(?:介于|between)\s*([\d.]+)\s*(?:和|至|到|~|-|and)\s*([\d.]+)/i)
  const gt = s.match(/(?:高于|超过|大于|>)\s*([\d.]+)/)
  const lt = s.match(/(?:低于|小于|<)\s*([\d.]+)/)
  const eq = s.match(/(?:等于|达到|==)\s*([\d.]+)/)
  if (between) {
    newRule.value.conditions = [{ operator: '>=', value: parseFloat(between[1]) }, { operator: '<=', value: parseFloat(between[2]) }]
    newRule.value.logic = 'and'
    newRule.value.operator = '>='
    newRule.value.threshold = parseFloat(between[1])
    parsed.push(`介于 ${between[1]}~${between[2]}`)
  } else if (gt) {
    newRule.value.conditions = [{ operator: '>', value: parseFloat(gt[1]) }]
    newRule.value.operator = '>'
    newRule.value.threshold = parseFloat(gt[1])
    parsed.push(`> ${gt[1]}`)
  } else if (lt) {
    newRule.value.conditions = [{ operator: '<', value: parseFloat(lt[1]) }]
    newRule.value.operator = '<'
    newRule.value.threshold = parseFloat(lt[1])
    parsed.push(`< ${lt[1]}`)
  } else if (eq) {
    newRule.value.conditions = [{ operator: '==', value: parseFloat(eq[1]) }]
    newRule.value.operator = '=='
    newRule.value.threshold = parseFloat(eq[1])
    parsed.push(`== ${eq[1]}`)
  }
  // 动作值：优先"开到/设为 N"，其次 启动/停止 关键字
  const a0 = newRule.value.actions[0]
  const setTo = s.match(/(?:开到|设为|设成|调到|set to|=)\s*(-?[\d.]+)/i)
  const stopWords = /停止|关闭|断开|停泵|停机|stop/i.test(s)
  const startWords = /启动|开启|打开|开始|start/i.test(s)
  if (setTo) {
    a0.value = setTo[1]; a0.actionType = 'set'
    parsed.push(`→ ${setTo[1]}`)
  } else if (stopWords) {
    a0.value = 'false'; a0.actionType = 'set'
    parsed.push('→ false')
  } else if (startWords) {
    a0.value = 'true'; a0.actionType = 'set'
    parsed.push('→ true')
  }
  // 防抖语义：回差 / 延时确认 / 冷却
  const hys = s.match(/(?:回差|回滞|hysteresis)\s*([\d.]+)/i)
  if (hys) { newRule.value.hysteresis = parseFloat(hys[1]); parsed.push(`回差 ${hys[1]}`) }
  const confirm = s.match(/(?:持续|延时确认|confirm)\s*([\d.]+)\s*秒|([\d.]+)\s*秒(?:后)?(?:确认|触发)/)
  if (confirm) { newRule.value.confirmSeconds = parseFloat(confirm[1] ?? confirm[2]); parsed.push(`确认 ${newRule.value.confirmSeconds}s`) }
  const cd = s.match(/(?:冷却|cooldown)\s*([\d.]+)/i)
  if (cd) { newRule.value.cooldown = parseFloat(cd[1]); parsed.push(`冷却 ${cd[1]}s`) }
  // 源/目标测点：语句里直接出现画布设备测点名时自动填入
  const hitSrc = sourcePointOptions.value.map(o => o.value).find(pn => pn && s.includes(pn))
  if (hitSrc) { newRule.value.sourcePoint = hitSrc; parsed.push(`源=${hitSrc}`) }
  const hitTgt = targetPointOptions.value.map(o => o.value).find(pn => pn && s.includes(pn))
  if (hitTgt) { a0.targetPoint = hitTgt; parsed.push(`目标=${hitTgt}`) }
  if (!parsed.length) { message.warning(t('scenarioEditor.oneSentenceFailed')); return }
  // 防抖语义/表达式/changed 只有协同引擎支持，自动路由
  if (Number(newRule.value.hysteresis) > 0 || Number(newRule.value.confirmSeconds) > 0
    || a0.actionType === 'expression' || newRule.value.operator === 'changed') {
    newRule.value.ruleType = 'collaboration'
  }
  message.success(t('scenarioEditor.oneSentenceParsed') + ' ' + parsed.join(', '))
}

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
  // v1.23.0: 动作链校验 + actions[0] 同步回旧字段（targetPoint/targetValue/actionType/expression）
  const actions = (newRule.value.actions?.length ? newRule.value.actions : actionsFromLegacy(newRule.value))
  if (!actions[0]?.targetPoint?.trim()) { message.warning(t('scenarioEditor.targetPointRequired') || 'Target point is required'); return }
  newRule.value.actions = actions
  newRule.value.targetPoint = actions[0].targetPoint
  newRule.value.targetValue = actions[0].value
  newRule.value.actionType = actions[0].actionType
  newRule.value.expression = actions[0].actionType === 'expression' ? actions[0].value : (newRule.value.expression || '')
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
      // v1.23.0: 防抖语义 + 动作链归一化（编辑再保存不丢字段）
      hysteresis: rule.hysteresis ?? rule.condition?.hysteresis ?? 0,
      confirmSeconds: rule.confirmSeconds ?? rule.condition?.confirm_seconds ?? 0,
      actions: Array.isArray(rule.actions) && rule.actions.length
        ? rule.actions.map(a => ({
            targetPoint: a.target_point || a.targetPoint || '',
            actionType: a.action_type || a.actionType || 'set',
            value: String(a.value ?? ''),
            delay: a.delay || 0,
          }))
        : null,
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

// ---------------------------------------------------------------------------
// v1.23.0: 规则 dict 构建（保存布局与「导出为模板」共用同一映射，避免两处逻辑漂移）
// ---------------------------------------------------------------------------
function buildRuleDict(r, ruleId, sourceDevId, targetDevId) {
  const base = {
    id: ruleId,
    name: r.name || 'Rule',
    source_device_id: sourceDevId || '',
    source_point: r.sourcePoint || 'value',
    target_device_id: targetDevId || '',
    target_point: r.targetPoint || 'alarm',
    enabled: true,
  }
  const cond = { operator: r.operator || '>', value: r.threshold || 0 }
  if (r.conditions?.length > 1 && r.conditions[0].operator !== 'changed') {
    cond.conditions = r.conditions
    cond.logic = r.logic || 'and'
  }
  // v1.23.0: 工业防抖语义透传（回差/延时确认，仅协同引擎支持）
  if (Number(r.hysteresis) > 0) cond.hysteresis = Number(r.hysteresis)
  if (Number(r.confirmSeconds) > 0) cond.confirm_seconds = Number(r.confirmSeconds)
  // FIXED(社区案例): expression 动作必须走协同引擎（scenario 引擎不支持表达式），
  // 存为 rule_type=collaboration + actions 数组；operator=changed 与防抖语义同样强制路由。
  const needsCollab = r.ruleType === 'collaboration' || r.actionType === 'expression' || r.operator === 'changed'
    || Number(r.hysteresis) > 0 || Number(r.confirmSeconds) > 0 || (r.actions?.length > 1)
  if (needsCollab) {
    const actions = (r.actions?.length ? r.actions : actionsFromLegacy(r)).map(a => ({
      target_device_id: targetDevId || '',
      target_point: a.targetPoint || '',
      action_type: a.actionType || 'set',
      value: a.actionType === 'expression' ? (a.value || 'value') : a.value,
      delay: Number(a.delay) || 0,
    }))
    return { ...base, rule_type: 'collaboration', condition: cond, actions, cooldown: r.cooldown || 0 }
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
    const rules = edges.value.filter(e => e.source && e.target)  // FIXED: 过滤无source/target的边
      .map(e => buildRuleDict(e.data?.rule || {}, e.id, e.source.replace('node-', ''), e.target.replace('node-', '')))
      .filter(r => r.source_device_id && r.target_device_id)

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
