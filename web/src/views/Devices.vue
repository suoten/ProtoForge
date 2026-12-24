<template>
  <div>
    <n-space vertical size="large">
      <n-space justify="space-between" align="center" class="pf-device-toolbar">
        <div>
          <div class="pf-section-title">{{ t('devices.title') }}</div>
          <div class="pf-section-desc">{{ t('devices.subtitle') }}</div>
        </div>
        <n-space align="center" size="small">
          <!-- 筛选 -->
          <n-select v-model:value="filterProtocol" :options="protocolOptions" :placeholder="t('devices.filterByProtocol')" clearable size="small" style="width:160px" />

          <!-- 批量操作区：选中时淡入，固定分区避免布局抖动 -->
          <transition name="pf-fade">
            <n-space v-if="selectedIds.length > 0" align="center" size="small" class="pf-batch-actions">
              <n-tag size="small" :bordered="false" type="info" round>{{ selectedIds.length }}</n-tag>
              <n-button size="small" type="primary" secondary @click="batchStart" :loading="batchLoading">
                <template #icon><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><polygon points="5 3 19 12 5 21 5 3"/></svg></template>
                {{ t('devices.batchStart') }}
              </n-button>
              <n-button size="small" type="warning" secondary @click="batchStop" :loading="batchLoading">
                <template #icon><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/></svg></template>
                {{ t('devices.batchStop') }}
              </n-button>
              <n-button size="small" type="error" secondary @click="batchDelete" :loading="batchLoading">
                <template #icon><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg></template>
                {{ t('devices.batchDelete') }}
              </n-button>
              <n-dropdown :options="batchMoreOptions" trigger="click" @select="onBatchMoreSelect" placement="bottom-end">
                <n-button size="small" tertiary :title="t('common.more')">
                  <template #icon><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/><circle cx="5" cy="12" r="1"/></svg></template>
                </n-button>
              </n-dropdown>
              <n-button size="small" quaternary @click="selectedIds = []">{{ t('common.cancel') }}</n-button>
            </n-space>
          </transition>

          <!-- 全局操作：全部启停（图标按钮组，悬浮提示） -->
          <n-button-group size="small">
            <n-button @click="startAllDevices" :loading="batchLoading" :title="t('devices.startAll')">
              <template #icon><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><polygon points="5 3 19 12 5 21 5 3"/></svg></template>
            </n-button>
            <n-button @click="stopAllDevices" :loading="batchLoading" :title="t('devices.stopAll')">
              <template #icon><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/></svg></template>
            </n-button>
          </n-button-group>

          <!-- 创建操作：split button，主按钮快速创建，下拉提供高级/批量 -->
          <n-button-group size="small">
            <n-button type="primary" @click="openQuickCreate">
              <template #icon><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg></template>
              {{ t('devices.quickCreate') }}
            </n-button>
            <n-dropdown :options="createOptions" @select="onCreateSelect" trigger="click" placement="bottom-end">
              <n-button type="primary" :title="t('common.more')">
                <template #icon><svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 9l6 6 6-6"/></svg></template>
              </n-button>
            </n-dropdown>
          </n-button-group>

          <!-- CSV导入导出 + 点表导入（v1.7.0） -->
          <n-button-group size="small">
            <n-button @click="showPointTableImport = true" :title="'点表导入向导（Excel/CSV，自动识别厂商地址风格）'">
              <template #icon><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg></template>
              点表
            </n-button>
            <n-button @click="exportCSV" :loading="csvLoading" :title="t('devices.exportCSV')">
              <template #icon><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg></template>
              CSV
            </n-button>
            <n-button @click="showCSVImport = true" :title="t('devices.importCSV')">
              <template #icon><svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg></template>
            </n-button>
          </n-button-group>
        </n-space>
      </n-space>

      <n-alert v-if="noProtocolRunning" type="warning" :bordered="false">
        <template #icon><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z M12 9v4 M12 17h.01"/></svg></template>
        {{ t('devices.noProtocolRunning') }}
        <n-button size="tiny" type="primary" @click="startNeededProtocols" :loading="startingNeeded" style="margin-left:8px">{{ t('devices.startNow') }}</n-button>
        <n-button size="tiny" quaternary @click="goProtocols" style="margin-left:4px">{{ t('devices.goStartProtocol') }}</n-button>
      </n-alert>
      <!-- FIXED(社区反馈 2026-12-24 UX): 部分协议未启动 —— 设备用到的协议停了也会连不上，
           仅提示"全部未启动"不够：列出设备实际用到但未启动的协议，就地一键启动 -->
      <n-alert v-else-if="stoppedProtocolsInUse.length" type="warning" :bordered="false">
        <template #icon><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z M12 9v4 M12 17h.01"/></svg></template>
        {{ t('devices.protocolsNotRunning', { names: stoppedProtocolsInUse.map(p => p.display_name || p.name).join('、') }) }}
        <n-button size="tiny" type="primary" @click="startNeededProtocols" :loading="startingNeeded" style="margin-left:8px">{{ t('devices.startNow') }}</n-button>
      </n-alert>

      <template v-if="dataLoading && devices.length === 0">
        <n-card v-for="i in 3" :key="i" size="small" style="margin-bottom:8px">
          <n-skeleton text :repeat="2" />
          <n-skeleton text style="width:60%" />
        </n-card>
      </template>
      <n-data-table v-else :columns="columns" :data="filteredDevices" :bordered="false"
        :pagination="{ pageSize: 15 }" :row-key="row => row.id" :loading="dataLoading"
        v-model:checked-row-keys="selectedIds" :single-line="false" />

      <EmptyState v-if="filteredDevices.length === 0 && !dataLoading"
        :title="t('devices.noDevices')"
        :description="t('devices.noDevicesDesc')"
        :actionText="t('devices.quickCreate')"
        actionIcon="M12 5v14M5 12h14"
        @action="openQuickCreate"
      />

      <n-modal v-model:show="showQuickCreateModal" preset="card" :title="t('devices.quickCreateDevice')" style="width:min(560px, 90vw)">
        <n-form ref="qcFormRef" :model="{ qcDeviceName, qcTemplateId }" :rules="qcRules" label-placement="top">
          <n-form-item :label="t('devices.selectDeviceTemplate')" path="qcTemplateId">
            <n-select v-model:value="qcTemplateId" :options="quickTemplateOptions" :placeholder="t('devices.searchTemplate')" filterable @update:value="onQcTemplateChange" />
          </n-form-item>
          <n-form-item :label="t('devices.nameYourDevice')" path="qcDeviceName">
            <n-input v-model:value="qcDeviceName" :placeholder="t('devices.deviceNamePlaceholder')" size="large" />
          </n-form-item>
          <n-text v-if="qcTemplateId" depth="3" style="font-size:12px;margin-bottom:8px;display:block">
            {{ t('devices.protocol') }}: {{ qcTemplateName }} | {{ t('devices.points') }}: {{ qcTemplatePoints }}
          </n-text>
          <!-- 客户端连接注意事项（数据驱动，FIXED-F4：由 MQTT 3.1.1 坑推广到全协议） -->
          <n-alert v-if="qcNotes.length" type="warning" :bordered="false" style="margin-bottom:8px">
            <div style="font-size:13px;line-height:1.6">
              <div style="font-weight:600;margin-bottom:4px">{{ t('devices.noteTitle') }}</div>
              <div v-for="(note, i) in qcNotes" :key="i">{{ note }}</div>
            </div>
          </n-alert>
          <!-- 协议配置：选择模板后自动加载，无配置时自动隐藏，不再单独成步 -->
          <div v-if="qcDeviceConfigFields.length > 0" style="margin-top:8px">
            <div style="font-weight:600;margin-bottom:8px;font-size:14px">{{ t('devices.config') }}</div>
            <n-form-item v-for="f in qcDeviceConfigFields" :key="f.key" :label="f.label" label-placement="left" label-width="140">
              <template v-if="f.type === 'select'">
                <n-select v-model:value="qcProtocolConfig[f.key]" :options="fieldOptionsWithLabels(f)" />
              </template>
              <template v-else-if="f.type === 'number'">
                <n-input-number v-model:value="qcProtocolConfig[f.key]" :min="f.min" :max="f.max" style="width:100%" />
              </template>
              <template v-else>
                <n-input v-model:value="qcProtocolConfig[f.key]" :placeholder="f.default || ''" />
              </template>
              <n-text v-if="fieldDescription(f)" depth="3" style="margin-left:8px;font-size:12px">{{ fieldDescription(f) }}</n-text>
            </n-form-item>
          </div>
        </n-form>
        <template #action>
          <n-space justify="end" style="width:100%">
            <n-button @click="showQuickCreateModal = false">{{ t('common.cancel') }}</n-button>
            <n-button type="primary" @click="doQuickCreate" :loading="qcLoading" :disabled="!qcTemplateId || !qcDeviceName">{{ t('devices.createAndStart') }}</n-button>
          </n-space>
        </template>
      </n-modal>

      <n-modal v-model:show="showCreateModal" preset="card" :title="t('devices.advancedCreateDevice')" style="width:min(640px, 90vw)">
        <n-form ref="createFormRef" :model="newDevice" :rules="createRules" label-placement="left" label-width="80">
          <n-form-item :label="t('devices.deviceId')" path="id"><n-input v-model:value="newDevice.id" :placeholder="t('devices.deviceIdPlaceholder')" /></n-form-item>
          <n-form-item :label="t('devices.deviceName')" path="name"><n-input v-model:value="newDevice.name" :placeholder="t('devices.deviceNamePlaceholder2')" /></n-form-item>
          <n-form-item :label="t('devices.protocol')" path="protocol"><n-select v-model:value="newDevice.protocol" :options="protocolOptions.filter(o => o.value)" @update:value="onAdvancedProtocolChange" /></n-form-item>
          <n-form-item :label="t('devices.createFromTemplate')"><n-select v-model:value="selectedTemplate" :options="templateOptions" :placeholder="t('devices.selectTemplate')" clearable /></n-form-item>
        </n-form>
        <div v-if="advancedConfigFields.length > 0" style="margin-top:8px">
          <div style="font-weight:600;margin-bottom:8px;font-size:14px">{{ t('devices.protocolConfig') }}</div>
          <!-- GB28181 设备配置引导 -->
          <n-alert v-if="newDevice.protocol === 'gb28181'" type="warning" :bordered="false" style="margin-bottom:8px">
            <div style="font-size:13px;line-height:1.6">
              <div style="font-weight:600;margin-bottom:4px">{{ t('devices.gb28181GuideTitle') }}</div>
              <!-- FIXED(UX): 引导同步显示当前实际填写的值，填没填一眼可见 -->
              <div>{{ t('devices.gb28181GuideSipAddr') }}: {{ advancedProtocolConfig.sip_server_addr || t('devices.gb28181NotSet') }}</div>
              <div>{{ t('devices.gb28181GuideSipPort') }}: {{ advancedProtocolConfig.sip_server_port ?? t('devices.gb28181NotSet') }}</div>
              <div>{{ t('devices.gb28181GuideSipServerId') }}: {{ advancedProtocolConfig.sip_server_id || t('devices.gb28181NotSet') }}</div>
              <div>{{ t('devices.gb28181GuideDeviceCode') }}: {{ advancedProtocolConfig.device_id || newDevice.id || t('devices.gb28181NotSet') }}</div>
              <div>{{ t('devices.gb28181GuideSipPassword') }}: {{ advancedProtocolConfig.password ? '●●●●●●' : t('devices.gb28181NotSet') }}</div>
            </div>
          </n-alert>
          <!-- 客户端连接注意事项（数据驱动，FIXED-F4） -->
          <n-alert v-if="createNotes.length" type="warning" :bordered="false" style="margin-bottom:8px">
            <div style="font-size:13px;line-height:1.6">
              <div style="font-weight:600;margin-bottom:4px">{{ t('devices.noteTitle') }}</div>
              <div v-for="(note, i) in createNotes" :key="i">{{ note }}</div>
            </div>
          </n-alert>
          <n-form :model="advancedProtocolConfig" label-placement="left" label-width="140">
            <n-form-item v-for="f in advancedConfigFields" :key="f.key" :label="f.label">
              <template v-if="f.type === 'select'">
                <n-select v-model:value="advancedProtocolConfig[f.key]" :options="fieldOptionsWithLabels(f)" />
              </template>
              <template v-else-if="f.type === 'number'">
                <n-input-number v-model:value="advancedProtocolConfig[f.key]" :min="f.min" :max="f.max" style="width:100%" />
              </template>
              <template v-else>
                <n-input v-model:value="advancedProtocolConfig[f.key]" :placeholder="f.default || ''" />
              </template>
            </n-form-item>
          </n-form>
        </div>
        <template #action>
          <n-space>
            <n-button @click="showCreateModal = false">{{ t('common.cancel') }}</n-button>
            <n-button type="primary" @click="createDevice" :loading="creating">{{ t('common.create') }}</n-button>
          </n-space>
        </template>
      </n-modal>

      <n-modal v-model:show="showEditModal" preset="card" :title="t('devices.editDevice')" style="width:min(1180px, 96vw)">
        <n-form ref="editFormRef" :model="editDevice" :rules="editRules" label-placement="left" label-width="80">
          <n-form-item :label="t('devices.deviceName')" path="name"><n-input v-model:value="editDevice.name" /></n-form-item>
          <n-form-item :label="t('devices.protocol')"><n-input :value="editDevice.protocol" disabled /></n-form-item>
        </n-form>
        <div v-if="editConfigFields.length > 0" style="margin-top:8px">
          <div style="font-weight:600;margin-bottom:8px;font-size:14px">{{ t('devices.protocolConfig') }}</div>
          <!-- 客户端连接注意事项（数据驱动，FIXED-F4） -->
          <n-alert v-if="editNotes.length" type="warning" :bordered="false" style="margin-bottom:8px">
            <div style="font-size:13px;line-height:1.6">
              <div style="font-weight:600;margin-bottom:4px">{{ t('devices.noteTitle') }}</div>
              <div v-for="(note, i) in editNotes" :key="i">{{ note }}</div>
            </div>
          </n-alert>
          <n-form :model="editProtocolConfig" label-placement="left" label-width="140">
            <n-form-item v-for="f in editConfigFields" :key="f.key" :label="f.label">
              <template v-if="f.type === 'select'">
                <n-select v-model:value="editProtocolConfig[f.key]" :options="fieldOptionsWithLabels(f)" :placeholder="f.default ? t('devices.defaultHint', { value: String(f.default) }) : ''" clearable />
              </template>
              <template v-else-if="f.type === 'number'">
                <n-input-number v-model:value="editProtocolConfig[f.key]" :min="f.min" :max="f.max" style="width:100%" :placeholder="f.default != null ? t('devices.defaultHint', { value: String(f.default) }) : ''" />
              </template>
              <template v-else>
                <n-input v-model:value="editProtocolConfig[f.key]" :placeholder="f.default || ''" />
              </template>
            </n-form-item>
          </n-form>
        </div>
        <n-divider />
        <n-space justify="space-between" align="center">
          <n-text strong>{{ t('templates.pointConfigCount', { n: (editDevice.points || []).length }) }}</n-text>
          <n-space>
            <n-button size="small" @click="openBatchAddPoints">{{ t('devices.batchAddPoints') }}</n-button>
            <n-button size="small" type="primary" @click="addEditDevicePoint">{{ t('scenarioEditor.addPoint') }}</n-button>
          </n-space>
        </n-space>
        <div v-if="!editDevice.points || editDevice.points.length === 0" style="text-align:center;padding:20px">
          <n-text depth="3">{{ t('templates.noPointsHint') }}</n-text>
        </div>
        <n-data-table v-else :columns="editDevicePointColumns" :data="editDevice.points" :bordered="false" size="small" :scroll-x="1250" style="margin-top:8px" />
        <template #action>
          <n-space>
            <n-button @click="showEditModal = false">{{ t('common.cancel') }}</n-button>
            <n-button type="primary" @click="saveEditDevice" :loading="saving">{{ t('common.save') }}</n-button>
          </n-space>
        </template>
      </n-modal>

      <!-- 批量添加测点（UX：按地址范围一键生成 N 个测点） -->
      <n-modal v-model:show="showBatchPointsModal" preset="card" :title="t('devices.batchAddPoints')" style="width:min(480px, 90vw)">
        <n-form :model="batchPointsForm" label-placement="left" label-width="110">
          <n-form-item :label="t('devices.namePrefix')"><n-input v-model:value="batchPointsForm.namePrefix" placeholder="point" /></n-form-item>
          <n-form-item :label="t('devices.startIndex')"><n-input-number v-model:value="batchPointsForm.startIndex" :min="1" style="width:100%" /></n-form-item>
          <n-form-item :label="t('common.count')"><n-input-number v-model:value="batchPointsForm.count" :min="1" :max="1000" style="width:100%" /></n-form-item>
          <n-form-item :label="t('common.address')"><n-input v-model:value="batchPointsForm.addressBase" placeholder="DT100 / 40001 / X0" />
            <template #feedback><n-text depth="3" style="font-size:12px">{{ t('devices.batchPointsAddrHint') }}</n-text></template>
          </n-form-item>
          <n-form-item :label="t('devices.dataType')"><n-select v-model:value="batchPointsForm.dataType" :options="batchPointsDataTypeOptions" style="width:100%" /></n-form-item>
          <n-form-item :label="t('devices.accessMode')"><n-select v-model:value="batchPointsForm.access" :options="batchPointsAccessOptions" style="width:100%" /></n-form-item>
          <n-form-item :label="t('devices.generator')"><n-select v-model:value="batchPointsForm.generatorType" :options="batchPointsGeneratorOptions" style="width:100%" /></n-form-item>
        </n-form>
        <template #action>
          <n-space>
            <n-button @click="showBatchPointsModal = false">{{ t('common.cancel') }}</n-button>
            <n-button type="primary" @click="confirmBatchAddPoints" :loading="batchPointsLoading">{{ t('common.confirm') }}</n-button>
          </n-space>
        </template>
      </n-modal>

      <!-- 批量克隆（UX：多从站/多设备一键生成，支持站号递增与地址偏移） -->
      <n-modal v-model:show="showBatchCloneModal" preset="card" :title="t('devices.batchClone')" style="width:min(480px, 90vw)">
        <n-form :model="batchCloneForm" label-placement="left" label-width="130">
          <n-form-item :label="t('common.count')"><n-input-number v-model:value="batchCloneForm.count" :min="1" :max="50" style="width:100%" /></n-form-item>
          <n-form-item :label="t('devices.namePattern')"><n-input v-model:value="batchCloneForm.namePattern" placeholder="{name}-{n}" />
            <template #feedback><n-text depth="3" style="font-size:12px">{{ t('devices.namePatternHint') }}</n-text></template>
          </n-form-item>
          <n-form-item :label="t('devices.incrementStation')">
            <n-space align="center">
              <n-switch v-model:value="batchCloneForm.incrementStation" size="small" />
              <n-input-number v-if="batchCloneForm.incrementStation" v-model:value="batchCloneForm.stationStart" :min="1" :max="247" size="small" style="width:110px" />
              <n-text v-if="batchCloneForm.incrementStation" depth="3" style="font-size:12px">{{ t('devices.stationStart') }}</n-text>
            </n-space>
          </n-form-item>
          <n-form-item :label="t('devices.offsetAddresses')">
            <n-space align="center">
              <n-switch v-model:value="batchCloneForm.offsetAddresses" size="small" />
              <n-input-number v-if="batchCloneForm.offsetAddresses" v-model:value="batchCloneForm.addressOffset" :min="1" size="small" style="width:110px" />
              <n-text v-if="batchCloneForm.offsetAddresses" depth="3" style="font-size:12px">{{ t('devices.addressOffsetPerCopy') }}</n-text>
            </n-space>
          </n-form-item>
        </n-form>
        <template #action>
          <n-space>
            <n-button @click="showBatchCloneModal = false">{{ t('common.cancel') }}</n-button>
            <n-button type="primary" @click="confirmBatchClone" :loading="batchCloneLoading">{{ t('common.confirm') }}</n-button>
          </n-space>
        </template>
      </n-modal>

      <!-- FIXED: 行内快速写值轻量对话框（设备列表一键直达） -->
      <n-modal v-model:show="qwVisible" preset="card" :title="t('devices.quickWriteTitle', { name: qwDevice?.name || '' })" style="width:min(460px, 92vw)">
        <n-space vertical size="small">
          <n-select v-model:value="qwPoint" :options="qwPoints.map(p => ({ label: p.name, value: p.name }))" :placeholder="t('devices.selectPoint')" filterable :loading="qwVisible && qwPoints.length === 0" />
          <n-input v-model:value="qwValue" :placeholder="t('devices.inputValue')" @keyup.enter="quickWriteDevicePoint" />
          <n-space justify="end" size="small">
            <n-button @click="qwVisible = false">{{ t('common.cancel') }}</n-button>
            <n-button type="primary" @click="quickWriteDevicePoint" :loading="qwLoading">{{ t('devices.write') }}</n-button>
          </n-space>
        </n-space>
      </n-modal>

      <n-modal v-model:show="showPointsModal" preset="card" :title="t('devices.devicePoints')" style="width:min(960px, 95vw)">
        <n-space v-if="currentViewDeviceInfo" align="center" size="small" style="margin-bottom:8px">
          <n-tag :type="currentViewDeviceInfo.status === 'online' ? 'success' : currentViewDeviceInfo.status === 'error' ? 'error' : 'default'" size="small" :bordered="false">{{ currentViewDeviceInfo.status || 'offline' }}</n-tag>
          <!-- FIXED(UX): GB28181 测点里的 online 是模拟数据，与真实 SIP 注册状态无关——这里展示链路真实状态 -->
          <n-tag v-if="gbLinkStatus" :type="gbLinkStatus.registered ? 'success' : 'warning'" size="small" :bordered="false">{{ gbLinkStatus.registered ? t('devices.gb28181Registered') : t('devices.gb28181NotRegistered') }}</n-tag>
          <n-text depth="3" style="font-size:12px">{{ currentViewDeviceInfo.name }} ({{ currentViewDeviceInfo.protocol }})</n-text>
          <n-text v-if="gbLinkStatus" depth="3" style="font-size:12px">{{ gbLinkStatus.server }} · {{ t('devices.gb28181Channels', { n: gbLinkStatus.channels }) }}<template v-if="gbLinkStatus.streaming"> · {{ t('devices.gb28181Streaming') }}</template></n-text>
        </n-space>
        <!-- FIXED(社区反馈 2026-12-24 UX): 小白连接卡片 —— IP/端口/从站号一目了然，免口算偏移 -->
        <n-alert v-if="connectionInfo" type="info" :bordered="false" style="margin-bottom:8px">
          <n-space align="center" size="small" wrap>
            <n-text style="font-size:13px">{{ t('devices.connectAddress') }}: <n-text code>{{ connectionInfo.hostPort }}</n-text></n-text>
            <n-divider vertical />
            <n-text style="font-size:13px">{{ t('devices.slaveIdLabel') }}: <n-text code>{{ connectionInfo.slave }}</n-text></n-text>
            <n-button size="tiny" secondary @click="copyConnectionInfo">{{ t('devices.copyConnection') }}</n-button>
            <n-button size="tiny" text type="primary" @click="openGuideFromDrawer">{{ t('devices.viewGuide') }}</n-button>
          </n-space>
          <div style="font-size:11px;margin-top:2px">{{ t('devices.offsetHint') }}</div>
        </n-alert>
        <n-data-table :columns="pointColumns" :data="currentPoints" :bordered="false" size="small" />
        <n-space vertical style="margin-top:12px">
          <n-text strong style="font-size:13px">{{ t('devices.quickWritePoint') }}</n-text>
          <n-space align="center" size="small">
            <n-select v-model:value="writePointName" :options="currentPoints.map(p => ({ label: pointAddressMap[p.name] ? `${p.name} (${pointAddressMap[p.name]})` : p.name, value: p.name }))" :placeholder="t('devices.selectPoint')" style="width:200px" size="small" filterable />
            <n-input v-model:value="writePointValue" :placeholder="t('devices.inputValue')" style="width:120px" size="small" />
            <n-button type="primary" size="small" @click="writeDevicePointQuick" :loading="writeLoading">{{ t('devices.write') }}</n-button>
            <n-tooltip trigger="hover">
              <template #trigger>
                <n-button size="small" type="warning" secondary @click="forcePointQuick" :loading="forceLoading" :disabled="!writePointName">{{ t('devices.force') }}</n-button>
              </template>
              {{ t('devices.forceHint') }}
            </n-tooltip>
            <n-button size="small" @click="releaseForceQuick" :loading="forceLoading" :disabled="!writePointName">{{ t('devices.releaseForce') }}</n-button>
            <n-divider vertical />
            <n-button size="small" @click="resetDevicePointQuick" :loading="resetLoading">{{ t('devices.resetPoint') }}</n-button>
            <n-button size="small" @click="resetAllPointsQuick" :loading="resetLoading">{{ t('devices.resetAllPoints') }}</n-button>
            <n-divider vertical />
            <n-tooltip trigger="hover">
              <template #trigger>
                <n-button size="small" tertiary @click="snapshotValues">{{ t('devices.snapshot') }}</n-button>
              </template>
              {{ t('devices.snapshotHint') }}
            </n-tooltip>
            <n-button size="small" tertiary :disabled="!hasSnapshot" @click="restoreSnapshot" :loading="restoreLoading">{{ t('devices.restoreSnapshot') }}</n-button>
          </n-space>
          <n-space v-if="Object.keys(forcedPoints).length" size="small" style="margin-top:4px" align="center">
            <n-text type="warning" style="font-size:12px">{{ t('devices.forcedList') }}</n-text>
            <n-tag v-for="(v, k) in forcedPoints" :key="k" size="tiny" type="warning" :bordered="false">{{ k }} = {{ v }}</n-tag>
          </n-space>
        </n-space>
      </n-modal>

      <n-modal v-model:show="showGuideModal" preset="card" :title="t('devices.connectionGuide')" style="width:min(680px, 90vw)">
        <div v-if="guideData">
          <n-space vertical size="large">
            <!-- FIXED(UX): GB28181 回带真实 SIP 链路状态（注册/平台/通道/推流） -->
            <n-alert v-if="guideData.link_status" :type="guideData.link_status.registered ? 'success' : 'warning'" :bordered="false">
              <div style="font-weight:600;margin-bottom:4px">{{ guideData.link_status.registered ? t('devices.gb28181Registered') : t('devices.gb28181NotRegistered') }}</div>
              <div style="font-size:12px;line-height:1.7">{{ guideData.link_status.gb_id }} → {{ guideData.link_status.server }} · {{ t('devices.gb28181Channels', { n: guideData.link_status.channels }) }}<template v-if="guideData.link_status.streaming"> · {{ t('devices.gb28181Streaming') }}</template></div>
            </n-alert>
            <n-alert v-if="guideData.host_warning" type="warning" :bordered="false">
              <div>{{ guideData.host_warning }}</div>
              <template v-if="guideData.docker_port_hint">
                <div style="margin-top:6px">{{ t('devices.dockerPortHint', { port: guideData.docker_port_hint.port }) }}</div>
                <pre style="margin:6px 0 0;padding:8px 10px;border-radius:6px;background:rgba(128,128,128,0.12);font-size:12px;line-height:1.6;font-family:Consolas,Monaco,monospace;white-space:pre-wrap">docker run ... {{ guideData.docker_port_hint.docker_run_flags }} ...

# 或 docker-compose.yml:
# ports:
#   {{ guideData.docker_port_hint.compose_line }}</pre>
              </template>
            </n-alert>
            <n-alert v-if="guideData.protocol_status !== 'running'" type="warning" :bordered="false">
              <div style="font-weight:600;margin-bottom:4px">{{ t('devices.protocolNotRunning') }}</div>
              <div>{{ t('devices.protocolNotRunningDesc') }}</div>
            </n-alert>
            <n-alert :type="guideData.mode === 'client' ? 'warning' : 'info'" :bordered="false">
              <template #icon>
                <svg v-if="guideData.mode === 'server'" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="2" width="20" height="8" rx="2"/><rect x="2" y="14" width="20" height="8" rx="2"/><circle cx="6" cy="6" r="1"/><circle cx="6" cy="18" r="1"/></svg>
                <svg v-else viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2"><path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4 M10 17l5-5-5-5 M15 12H3"/></svg>
              </template>
              <div style="font-weight:600;margin-bottom:4px">{{ guideData.mode_label }}</div>
              <div>{{ guideData.mode_desc }}</div>
            </n-alert>

            <div v-if="guideData.mode === 'server'">
              <div style="font-weight:600;margin-bottom:8px">{{ guideData.connect_hint }}</div>
              <n-card size="small" embedded>
                <div v-for="(val, key) in (guideData.connection_info || {})" :key="key" style="display:flex;justify-content:space-between;padding:4px 0;border-bottom:1px solid rgba(255,255,255,0.06)">
                  <n-text depth="3">{{ key }}</n-text>
                  <n-text code>{{ val }}</n-text>
                </div>
              </n-card>
            </div>

            <div v-if="guideData.mode === 'client'">
              <div style="font-weight:600;margin-bottom:8px">{{ guideData.connect_hint }}</div>
              <n-card size="small" embedded>
                <div v-for="(val, key) in (guideData.connection_info || {})" :key="key" style="display:flex;justify-content:space-between;padding:4px 0;border-bottom:1px solid rgba(255,255,255,0.06)">
                  <n-text depth="3">{{ key }}</n-text>
                  <n-text code>{{ val }}</n-text>
                </div>
              </n-card>
            </div>

            <div v-if="guideData.code_examples && Object.keys(guideData.code_examples).length > 0">
              <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px">
                <div style="font-weight:600">{{ t('devices.codeExamples') }}</div>
                <n-button-group size="tiny">
                  <n-button v-for="(_, lang) in (guideData.code_examples || {})" :key="lang"
                    :type="guideLang === lang ? 'primary' : 'default'"
                    @click="guideLang = lang">
                    {{ {python:'Python',csharp:'C#',java:'Java',go:'Go'}[lang] || lang }}
                  </n-button>
                </n-button-group>
              </div>
              <n-card size="small" embedded>
                <pre style="margin:0;white-space:pre-wrap;font-size:13px;line-height:1.6;font-family:Consolas,Monaco,monospace">{{ (guideData.code_examples || {})[guideLang] || guideData.code_example }}</pre>
              </n-card>
            </div>
            <div v-else-if="guideData.code_example">
              <div style="font-weight:600;margin-bottom:8px">{{ t('devices.codeExamples') }}</div>
              <n-card size="small" embedded>
                <pre style="margin:0;white-space:pre-wrap;font-size:13px;line-height:1.6;font-family:Consolas,Monaco,monospace">{{ guideData.code_example }}</pre>
              </n-card>
            </div>
          </n-space>
        </div>
        <template #action>
          <n-button @click="showGuideModal = false">{{ t('common.close') }}</n-button>
          <n-button type="primary" @click="copyGuide">{{ t('devices.copyCode') }}</n-button>
        </template>
      </n-modal>

      <n-modal v-model:show="showBatchCreateModal" preset="card" :title="t('devices.batchCreateDevice')" style="width:min(640px, 90vw)">
        <n-space vertical>
          <n-alert type="info" :bordered="false">{{ t('devices.batchCreateDesc') }}</n-alert>
          <n-form ref="batchFormRef" :model="batchForm" :rules="batchRules" label-placement="left" label-width="100">
            <n-form-item :label="t('devices.template')" path="templateId">
              <n-select v-model:value="batchForm.templateId" :options="quickTemplateOptions" :placeholder="t('devices.selectDeviceTemplate')" filterable />
            </n-form-item>
            <n-form-item :label="t('devices.count')">
              <n-input-number v-model:value="batchForm.count" :min="1" :max="50" style="width:100%" />
            </n-form-item>
            <n-form-item :label="t('devices.namePrefix')" path="namePrefix">
              <n-input v-model:value="batchForm.namePrefix" :placeholder="t('devices.namePrefixPlaceholder')" />
            </n-form-item>
            <n-form-item :label="t('devices.idPrefix')" path="idPrefix">
              <n-input v-model:value="batchForm.idPrefix" :placeholder="t('devices.idPrefixPlaceholder')" />
            </n-form-item>
          </n-form>
        </n-space>
        <template #action>
          <n-space>
            <n-button @click="showBatchCreateModal = false">{{ t('common.cancel') }}</n-button>
            <n-button type="primary" @click="doBatchCreate" :loading="batchCreating">{{ t('devices.batchCreate') }}</n-button>
          </n-space>
        </template>
      </n-modal>

      <n-modal v-model:show="showPipelineModal" preset="card" :title="t('devices.pipelineVerify')" style="width:min(780px, 90vw)">
        <n-space vertical size="large" v-if="pipelineResult">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:8px 0">
            <div v-for="(step, idx) in pipelineSteps" :key="idx" style="display:flex;align-items:center;gap:4px">
              <div :style="{
                width:'36px',height:'36px',borderRadius:'50%',display:'flex',alignItems:'center',justifyContent:'center',
                fontSize:'15px',fontWeight:600,
                background: getPipelineStepStatus(idx) === 'success' ? '#10b981' : getPipelineStepStatus(idx) === 'error' ? '#ef4444' : '#64748b',
                color:'#fff'
              }">
                <svg v-if="getPipelineStepStatus(idx) === 'success'" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="#fff" stroke-width="3"><polyline points="20 6 9 17 4 12"/></svg>
                <svg v-else-if="getPipelineStepStatus(idx) === 'error'" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="#fff" stroke-width="3"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
                <span v-else>{{ idx + 1 }}</span>
              </div>
              <div>
                <div style="font-size:13px;font-weight:500">{{ step.label }}</div>
                <div style="font-size:11px;color:#94a3b8">{{ getPipelineStepDesc(idx) }}</div>
              </div>
              <svg v-if="idx < pipelineSteps.length - 1" viewBox="0 0 24 24" width="20" height="20"
                fill="none" stroke="#94a3b8" stroke-width="2"><path d="M5 12h14M12 5l7 7-7 7"/></svg>
            </div>
          </div>

          <n-card v-if="pipelineResult.data_comparison && pipelineResult.data_comparison.length > 0"
            size="small" :title="t('devices.dataComparison')">
            <n-data-table :columns="pipelineComparisonColumns" :data="pipelineResult.data_comparison"
              :bordered="false" size="small" />
          </n-card>

          <n-alert v-if="pipelineResult.skipped" type="warning" :bordered="false">
            <div style="font-weight:600;margin-bottom:4px">{{ t('devices.edgeliteNotConfigured') }}</div>
            <div>{{ pipelineResult.suggestion || t('devices.edgeliteNotConfiguredDesc') }}</div>
            <n-button type="primary" size="small" style="margin-top:8px" @click="$router.push('/settings')">
              {{ t('devices.goToSettings') }}
            </n-button>
          </n-alert>
          <n-alert v-else-if="pipelineResult.ok" type="success" :bordered="false">
            {{ t('devices.pipelineVerifySuccess') }}
          </n-alert>
          <n-alert v-else-if="pipelineResult.steps?.auth?.ok === false" type="error" :bordered="false">
            <div style="font-weight:600;margin-bottom:4px">{{ t('devices.authFailed') }}</div>
            <div>{{ pipelineResult.steps.auth.error }}</div>
            <div style="margin-top:4px;font-size:12px;color:#94a3b8">{{ pipelineResult.steps.auth.suggestion || t('devices.authFailedDesc') }}</div>
            <n-button type="primary" size="small" style="margin-top:8px" @click="$router.push('/settings')">
              {{ t('devices.goToSettings') }}
            </n-button>
          </n-alert>
          <n-alert v-else-if="pipelineResult.steps?.register?.ok === false" type="warning" :bordered="false">
            <div style="font-weight:600;margin-bottom:4px">{{ t('devices.deviceNotRegistered') }}</div>
            <div>{{ t('devices.deviceNotRegisteredDesc') }}</div>
            <n-button type="primary" size="small" style="margin-top:8px" @click="pushFromPipeline" :loading="pipelinePushLoading">
              {{ t('devices.pushRegisterToEdgeLite') }}
            </n-button>
          </n-alert>
          <n-alert v-else-if="pipelineResult.steps?.connect?.ok === false" type="error" :bordered="false">
            <div style="font-weight:600;margin-bottom:4px">{{ t('devices.edgeliteCannotConnect') }}</div>
            <div style="white-space:pre-line">{{ pipelineResult.steps.connect.error }}</div>
            <div v-if="pipelineResult.steps.connect.driver_config" style="margin-top:8px;padding:8px;background:rgba(0,0,0,0.04);border-radius:4px;font-size:12px">
              <div style="font-weight:500;margin-bottom:4px">{{ t('devices.driverConfigLabel') }}</div>
              <div v-for="(val, key) in pipelineResult.steps.connect.driver_config" :key="key" style="display:flex;justify-content:space-between;padding:2px 0;border-bottom:1px solid rgba(255,255,255,0.06)">
                <n-text depth="3">{{ key }}</n-text>
                <n-text code>{{ val }}</n-text>
              </div>
            </div>
          </n-alert>
          <n-alert v-else-if="pipelineResult.steps?.collect?.ok === false" type="warning" :bordered="false">
            <div style="font-weight:600;margin-bottom:4px">{{ t('devices.edgeliteNoData') }}</div>
            <div>{{ pipelineResult.steps.collect.error }}</div>
            <div style="margin-top:4px;font-size:12px;color:#94a3b8">{{ t('devices.edgeliteNoDataDesc') }}</div>
          </n-alert>
        </n-space>
        <n-space v-else-if="pipelineLoading" vertical align="center" style="padding:40px 0">
          <n-spin size="large" />
          <n-text depth="3">{{ t('devices.verifyingPipeline') }}</n-text>
        </n-space>
        <template #action>
          <n-button @click="showPipelineModal = false">{{ t('common.close') }}</n-button>
          <n-button type="primary" @click="rerunPipelineVerify" :loading="pipelineLoading">{{ t('devices.reverify') }}</n-button>
        </template>
      </n-modal>

      <n-modal v-model:show="showDetailModal" preset="card" :title="t('devices.deviceDetail')" style="width:min(860px, 95vw)">
        <n-spin :show="detailLoading">
          <n-space v-if="detailData" vertical size="large">
            <!-- 状态机 -->
            <n-card size="small" :title="t('devices.stateMachine')">
              <n-space align="center" size="small" style="margin-bottom:8px">
                <n-text depth="3">{{ t('devices.currentState') }}:</n-text>
                <n-tag :type="stateTagType(detailData.state?.state)" size="small" :bordered="false">{{ detailData.state?.state || '-' }}</n-tag>
                <n-text v-if="detailData.state?.uptime" depth="3" style="font-size:12px">({{ detailData.state.uptime }})</n-text>
              </n-space>
              <n-space align="center" size="small" style="margin-bottom:8px">
                <n-select v-model:value="stateEventValue" :options="stateEventOptions" :placeholder="t('devices.stateEvent')" size="small" style="width:160px" />
                <n-input v-model:value="stateReasonValue" :placeholder="t('devices.stateReason')" size="small" style="width:200px" />
                <n-button type="primary" size="small" @click="doStateTransition" :loading="stateTransitionLoading">{{ t('devices.stateTransition') }}</n-button>
              </n-space>
              <n-text v-if="detailData.state?.history?.length" depth="3" style="font-size:12px">{{ t('devices.stateHistory') }}:</n-text>
              <n-data-table v-if="detailData.state?.history?.length" :columns="stateHistoryColumns" :data="detailData.state.history" :bordered="false" size="small" :max-height="200" />
            </n-card>

            <!-- 客户端访问地址（实际寄存器记法 / NodeId） -->
            <n-card size="small" :title="t('devices.resolvedAddresses')">
              <n-space align="center" size="small" style="margin-bottom:8px">
                <n-button size="tiny" type="primary" secondary @click="copyResolvedAddresses" :disabled="resolvedAddresses.length === 0">{{ t('devices.copyResolvedAddresses') }}</n-button>
                <n-text depth="3" style="font-size:12px">{{ t('devices.resolvedAddressesHint') }}</n-text>
              </n-space>
              <n-data-table v-if="resolvedAddresses.length > 0" :columns="resolvedAddressColumns" :data="resolvedAddresses" :bordered="false" size="small" :max-height="240" />
              <n-text v-else depth="3" style="font-size:12px">{{ t('devices.noResolvedAddresses') }}</n-text>
            </n-card>

            <!-- 故障注入 -->
            <n-card size="small" :title="t('devices.faultInjection')">
              <n-space align="center" wrap size="small" style="margin-bottom:8px">
                <n-select v-model:value="faultForm.fault_type" :options="faultTypeOptions" :placeholder="t('devices.faultType')" size="small" style="width:140px" />
                <n-input v-model:value="faultForm.target" :placeholder="t('devices.faultTarget')" size="small" style="width:120px" />
                <n-input-number v-model:value="faultForm.duration" :placeholder="t('devices.faultDuration')" size="small" style="width:100px" />
                <n-select v-model:value="faultForm.severity" :options="severityOptions" :placeholder="t('devices.faultSeverity')" size="small" style="width:90px" />
                <n-select v-model:value="faultForm.trigger_mode" :options="triggerModeOptions" :placeholder="t('devices.faultTriggerMode')" size="small" style="width:90px" />
                <n-button type="warning" size="small" @click="doInjectFault" :loading="faultInjectLoading">{{ t('devices.injectFault') }}</n-button>
              </n-space>
              <n-space v-if="detailData.faults?.length > 0" align="center" size="small" style="margin-bottom:4px">
                <n-text depth="3" style="font-size:12px">{{ detailData.faults.length }} {{ t('devices.faultInjection') }}</n-text>
                <n-button size="tiny" type="error" tertiary @click="doClearFaults">{{ t('devices.clearAllFaults') }}</n-button>
              </n-space>
              <n-data-table v-if="detailData.faults?.length > 0" :columns="faultColumns" :data="detailData.faults" :bordered="false" size="small" :max-height="200" />
              <n-text v-else depth="3" style="font-size:12px">{{ t('devices.noFaults') }}</n-text>
            </n-card>

            <!-- 控制回路 -->
            <n-card size="small" :title="t('devices.controlLoops')">
              <n-space align="center" wrap size="small" style="margin-bottom:8px">
                <n-input v-model:value="loopForm.loop_id" :placeholder="t('devices.loopId')" size="small" style="width:100px" />
                <n-select v-model:value="loopForm.loop_type" :options="loopTypeOptions" :placeholder="t('devices.loopType')" size="small" style="width:100px" />
                <n-input v-model:value="loopForm.setpoint_point" :placeholder="t('devices.setpoint')" size="small" style="width:120px" />
                <n-input v-model:value="loopForm.measurement_point" :placeholder="t('devices.measurement')" size="small" style="width:120px" />
                <n-input v-model:value="loopForm.output_point" :placeholder="t('devices.outputPoint')" size="small" style="width:120px" />
                <n-button type="primary" size="small" @click="doAddControlLoop" :loading="loopAddLoading">{{ t('devices.addControlLoop') }}</n-button>
              </n-space>
              <n-data-table v-if="detailData.control_loops?.length > 0" :columns="controlLoopColumns" :data="detailData.control_loops" :bordered="false" size="small" :max-height="200" />
              <n-text v-else depth="3" style="font-size:12px">{{ t('devices.noControlLoops') }}</n-text>
            </n-card>

            <!-- 网络仿真状态 -->
            <n-card size="small" :title="t('devices.networkSimulation')">
              <n-space align="center" size="small">
                <n-tag v-if="detailData.network_sim" :type="detailData.network_sim.enabled ? 'success' : 'default'" size="small" :bordered="false">
                  {{ detailData.network_sim.enabled ? t('devices.networkEnabled') : t('devices.networkDisabled') }}
                </n-tag>
                <n-text v-if="detailData.network_sim && detailData.network_sim.enabled && detailData.network_sim.profile" depth="3" style="font-size:12px">
                  {{ t('devices.networkLatency') }}: {{ detailData.network_sim.profile.latency_ms }}ms |
                  {{ t('devices.networkJitter') }}: {{ detailData.network_sim.profile.jitter_ms }}ms |
                  {{ t('devices.networkPacketLoss') }}: {{ (detailData.network_sim.profile.packet_loss_rate * 100).toFixed(1) }}%
                </n-text>
                <n-button size="tiny" @click="showNetworkModal = true">{{ t('devices.configureNetwork') }}</n-button>
              </n-space>
            </n-card>
          </n-space>
        </n-spin>
        <template #action>
          <n-button @click="showDetailModal = false">{{ t('common.close') }}</n-button>
        </template>
      </n-modal>

      <!-- 网络仿真配置弹窗 -->
      <n-modal v-model:show="showNetworkModal" preset="card" :title="t('devices.configureNetwork')" style="width:min(480px, 90vw)">
        <n-space vertical size="medium">
          <n-form-item :label="t('devices.networkProfile')">
            <n-select v-model:value="networkForm.profile" :options="networkProfileOptions" />
          </n-form-item>
          <n-form-item :label="t('devices.networkEnabled')">
            <n-switch v-model:value="networkForm.enabled" />
          </n-form-item>
        </n-space>
        <template #action>
          <n-space>
            <n-button @click="showNetworkModal = false">{{ t('common.cancel') }}</n-button>
            <n-button type="primary" @click="doConfigureNetwork" :loading="networkConfigLoading">{{ t('common.confirm') }}</n-button>
          </n-space>
        </template>
      </n-modal>

      <!-- 点表导入向导（v1.7.0） -->
      <PointTableImport v-model:show="showPointTableImport" @imported="loadData" />

      <!-- CSV导入弹窗 -->
      <n-modal v-model:show="showCSVImport" preset="card" :title="t('devices.importCSV')" style="width:min(640px, 90vw)">
        <n-space vertical size="large">
          <n-alert type="info" :bordered="false">
            <div style="font-size:13px; line-height:1.6">
              CSV格式：device_id, device_name, protocol, point_name, address, data_type, unit, description, access, generator_type, min_value, max_value, fixed_value<br/>
              每个点位一行，相同device_id的行会被合并为一个设备。
            </div>
          </n-alert>
          <n-upload :show-file-list="false" accept=".csv,.txt" @change="handleCSVFileUpload">
            <n-button size="small">选择CSV文件</n-button>
          </n-upload>
          <n-input v-model:value="csvText" type="textarea" :rows="10" placeholder="粘贴CSV内容或上传文件..." />
          <n-space align="center">
            <n-switch v-model:value="csvAutoStart" />
            <span style="font-size:13px">导入后自动启动设备</span>
          </n-space>
          <n-space justify="end">
            <n-button @click="showCSVImport = false">{{ t('common.cancel') }}</n-button>
            <n-button type="primary" @click="importCSV" :loading="csvLoading">{{ t('common.import') }}</n-button>
          </n-space>
        </n-space>
      </n-modal>

    </n-space>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount, h, unref } from 'vue'
import { NSpace, NSelect, NButton, NButtonGroup, NDataTable, NModal, NForm, NFormItem, NInput, NInputNumber, NTag,
  NText, NAlert, NSpin, NCard, NSkeleton, NDropdown, NDivider, NTooltip, NSwitch, useMessage, useDialog } from 'naive-ui'
import { useRouter } from 'vue-router'
import api from '../api.js'
import { useI18n, getLocale } from '../i18n.js'
import { PROTOCOL_NOTES } from '../protocolNotes.js'
import { nextFreeModbusAddress, nextPointName } from '../utils.js'
import { protocolLabels, deviceStatusMap, popularTemplateIds, defaultPointConfig, defaultProtocol,
  dataTypeOptions as _dataTypeOptions, generatorTypeOptions as _generatorTypeOptions, accessModeOptions as _accessModeOptions,
  generatorConfigSchema as _generatorConfigSchema } from '../constants.js'
import EmptyState from '../components/EmptyState.vue'
import PointTableImport from '../components/PointTableImport.vue'

const router = useRouter()
const message = useMessage()
const { t, formatDate } = useI18n()
const dialog = useDialog()
const devices = ref([])
const selectedIds = ref([])
const batchLoading = ref(false)
const csvLoading = ref(false)
const showCSVImport = ref(false)
const showPointTableImport = ref(false)
const csvText = ref('')
const csvAutoStart = ref(true)
const dataLoading = ref(false)
const pushLoading = ref(false)
const protocols = ref([])
const templates = ref([])
const filterProtocol = ref(null)
const showCreateModal = ref(false)
const showQuickCreateModal = ref(false)
const showEditModal = ref(false)
const showPointsModal = ref(false)
const showGuideModal = ref(false)
const guideData = ref(null)
const guideLang = ref('python')
const creating = ref(false)
const saving = ref(false)
const currentPoints = ref([])
const pointAddressMap = ref({})   // FIXED: 点位名 → 展示地址（含 Modbus 5位规范地址）
const gbLinkStatus = ref(null)   // FIXED(UX): GB28181 真实 SIP 链路状态（连接指南接口回带）
const currentViewProtocol = ref('')
const selectedTemplate = ref(null)
const editDevice = ref({ id: '', name: '', protocol: '', protocol_config: {} })
const editProtocolConfig = ref({})
let editOriginalProtocolConfig = {} // FIXED(v1.6.31): 编辑保存时与默认值比对，防止默认值固化
let editConfigDefaults = {} // FIXED(v1.6.31): 编辑弹窗加载的 defaults 快照
const editConfigFields = ref([])
const newDevice = ref({ id: '', name: '', protocol: defaultProtocol, points: [] })
const advancedProtocolConfig = ref({})
const advancedConfigFields = ref([])
const qcTemplateId = ref(null)
const qcDeviceName = ref('')
const qcLoading = ref(false)
const qcProtocolConfig = ref({})
const qcDeviceConfigFields = ref([])
const qcProtocol = ref('')

// FIXED-F4: 客户端连接注意事项（数据驱动，随协议与语言联动）
function _notesFor(protocol) {
  const entry = PROTOCOL_NOTES[protocol]
  if (!entry) return []
  const lang = getLocale() === 'zh' ? 'zh' : 'en'
  return entry.items[lang] || []
}
const qcNotes = computed(() => _notesFor(qcProtocol.value))
const createNotes = computed(() => _notesFor(newDevice.value.protocol))
const editNotes = computed(() => _notesFor(editDevice.value.protocol))

const showPipelineModal = ref(false)
const pipelineResult = ref(null)
const pipelineLoading = ref(false)
const pipelinePushLoading = ref(false)
const pipelineDeviceId = ref('')

const showBatchCreateModal = ref(false)
const batchCreating = ref(false)
const batchForm = ref({ templateId: null, count: 5, namePrefix: '', idPrefix: '' })

const writePointName = ref('')
const writePointValue = ref('')
const writeLoading = ref(false)

// FIXED: 行内快速写值 —— 设备列表直接弹出轻量对话框，不再需要打开详情找面板
const qwVisible = ref(false)
const qwDevice = ref(null)
const qwPoints = ref([])
const qwPoint = ref('')
const qwValue = ref('')
const qwLoading = ref(false)

async function openQuickWrite(row) {
  qwDevice.value = row
  qwPoint.value = ''
  qwValue.value = ''
  qwPoints.value = []
  qwVisible.value = true
  try {
    const res = await api.getDevicePoints(row.id)
    qwPoints.value = Array.isArray(res?.points) ? res.points : []
  } catch { /* 静默，下拉为空即可 */ }
}

async function quickWriteDevicePoint() {
  if (!qwDevice.value || !qwPoint.value) { message.warning(t('devices.pleaseSelectPoint')); return }
  qwLoading.value = true
  try {
    const dt = qwPoints.value.find(p => p.name === qwPoint.value)?.data_type || ''
    let value = String(qwValue.value ?? '').trim()
    if (dt === 'bool') value = ['true', '1', 'on', 'yes'].includes(value.toLowerCase())
    else if (['int16', 'int32', 'uint16', 'uint32'].includes(dt)) value = parseInt(value, 10)
    else if (['float32', 'float64'].includes(dt)) value = parseFloat(value)
    await api.writeDevicePoint(qwDevice.value.id, qwPoint.value, value)
    message.success(t('devices.writeSuccess', { name: qwPoint.value }))
    qwVisible.value = false
  } catch (e) {
    message.error(t('devices.writeFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally { qwLoading.value = false }
}
const resetLoading = ref(false)
const currentViewDeviceId = ref('')
const currentViewDeviceInfo = ref(null)

// ---------------------------------------------------------------------------
// FIXED(社区反馈 2026-12-24 UX): P0-2 小白连接卡片 —— 测点弹窗顶部直接给出
// "127.0.0.1:端口 + 从站号"，一键复制；免去新手到连接指南里翻参数
// ---------------------------------------------------------------------------
const connectionInfo = computed(() => {
  const info = currentViewDeviceInfo.value
  if (!info) return null
  const proto = protocols.value.find(p => p.name === (info.protocol || ''))
  const port = proto?.effective_port ?? proto?.default_port ?? proto?.running_config?.port ?? ''
  if (!port) return null
  const cfg = info.protocol_config || {}
  const slave = cfg.slave_id ?? cfg.unit_id ?? info.slave_id ?? 1
  return { hostPort: `127.0.0.1:${port}`, slave, text: `127.0.0.1:${port} · slave=${slave}` }
})
async function copyConnectionInfo() {
  try {
    await navigator.clipboard.writeText(connectionInfo.value?.text || '')
    message.success(t('devices.copied'))
  } catch { message.error(t('devices.copyFailed')) }
}
function openGuideFromDrawer() {
  if (currentViewDeviceId.value) showGuide(currentViewDeviceId.value)
}
let pointsPollingTimer = null
let pointsPollingInFlight = false
const togglingIds = ref(new Set())
const deletingIds = ref(new Set())

const qcFormRef = ref(null)
const createFormRef = ref(null)
const editFormRef = ref(null)
const batchFormRef = ref(null)

// 设备详情
const showDetailModal = ref(false)
const detailLoading = ref(false)
const detailData = ref(null)
const detailDeviceId = ref('')
const stateTransitionLoading = ref(false)
const stateEventValue = ref('')
const stateReasonValue = ref('')
const faultInjectLoading = ref(false)
const loopAddLoading = ref(false)

// 网络仿真
const showNetworkModal = ref(false)
const networkConfigLoading = ref(false)
const networkForm = ref({ profile: 'wan', enabled: false })
const networkProfileOptions = computed(() => [
  { label: t('devices.networkIdeal') || 'Ideal', value: 'ideal' },
  { label: 'LAN', value: 'lan' },
  { label: 'WAN', value: 'wan' },
  { label: t('devices.wireless') || 'Wireless', value: 'wireless' },
  { label: t('devices.networkSatellite') || 'Satellite', value: 'satellite' },
  { label: t('devices.degraded') || 'Degraded', value: 'degraded' },
])
const faultForm = ref({ fault_type: 'sensor_drift', target: '*', duration: -1, severity: 'medium', trigger_mode: 'manual' })
const loopForm = ref({ loop_id: '', loop_type: 'simple', setpoint_point: '', measurement_point: '', output_point: '' })

const faultTypeOptions = computed(() => [
  { label: t('devices.faultTypeSensorStuck'), value: 'sensor_stuck' },
  { label: t('devices.faultTypeSensorDrift'), value: 'sensor_drift' },
  { label: t('devices.faultTypeSensorNoise'), value: 'sensor_noise' },
  { label: t('devices.faultTypeSensorFailure'), value: 'sensor_failure' },
  { label: t('devices.faultTypeCommLoss'), value: 'comm_loss' },
  { label: t('devices.faultTypeCommDelay'), value: 'comm_delay' },
  { label: t('devices.faultTypeCommIntermittent'), value: 'comm_intermittent' },
  { label: t('devices.faultTypeDeviceFailure'), value: 'device_failure' },
  { label: t('devices.faultTypeActuatorStuck'), value: 'actuator_stuck' },
])

const severityOptions = computed(() => [
  { label: t('devices.severityLow'), value: 'low' },
  { label: t('devices.severityMedium'), value: 'medium' },
  { label: t('devices.severityHigh'), value: 'high' },
  { label: t('devices.severityCritical'), value: 'critical' },
])

const triggerModeOptions = computed(() => [
  { label: t('devices.triggerManual'), value: 'manual' },
  { label: t('devices.triggerRandom'), value: 'random' },
  { label: t('devices.triggerScheduled'), value: 'scheduled' },
  { label: t('devices.triggerConditional'), value: 'conditional' },
])

const stateEventOptions = computed(() => [
  { label: t('devices.eventStart'), value: 'start' },
  { label: t('devices.eventStop'), value: 'stop' },
  { label: t('devices.eventStartupComplete'), value: 'startup_complete' },
  { label: t('devices.eventStopComplete'), value: 'stop_complete' },
  { label: t('devices.eventFault'), value: 'fault' },
  { label: t('devices.eventReset'), value: 'reset' },
  { label: t('devices.eventMaintenance'), value: 'maintenance' },
  { label: t('devices.eventMaintenanceComplete'), value: 'maintenance_complete' },
  { label: t('devices.eventProgramMode'), value: 'program_mode' },
  { label: t('devices.eventProgramExit'), value: 'program_exit' },
  { label: t('devices.eventDeviceFailure'), value: 'device_failure' },
])

const loopTypeOptions = computed(() => [
  { label: t('devices.loopTypeSimple'), value: 'simple' },
  { label: t('devices.loopTypeCascade'), value: 'cascade' },
  { label: t('devices.loopTypeFeedforward'), value: 'feedforward' },
])

const stateHistoryColumns = computed(() => [
  { title: t('devices.stateEvent'), key: 'trigger', width: 120 },
  { title: t('devices.currentState'), key: 'from_state', width: 120, render: (row) => `${row.from_state || '-'} → ${row.to_state || '-'}` },
  { title: t('devices.stateReason'), key: 'reason', width: 160 },
  { title: t('common.detail'), key: 'timestamp', width: 160, render: (row) => row.timestamp ? formatDate(row.timestamp) : '-' },
])

const faultColumns = computed(() => [
  { title: t('devices.faultType'), key: 'fault_type', width: 120 },
  { title: t('devices.faultTarget'), key: 'target_point', width: 100 },
  { title: t('devices.faultSeverity'), key: 'severity', width: 80 },
  { title: t('devices.faultTriggerMode'), key: 'trigger_mode', width: 90 },
  { title: t('common.status'), key: 'active', width: 70, render: (row) => h(NTag, { size: 'tiny', type: row.active ? 'error' : 'default', bordered: false }, () => row.active ? t('devices.faultActive') : t('devices.faultInactive')) },
  {
    title: t('common.action'), key: 'actions', width: 70,
    render: (row) => h(NButton, { size: 'tiny', type: 'error', tertiary: true, onClick: () => doRemoveFault(row.fault_id || row.id) }, () => t('common.remove')),
  },
])

const controlLoopColumns = computed(() => [
  { title: t('devices.loopId'), key: 'loop_id', width: 100 },
  { title: t('devices.loopType'), key: 'loop_type', width: 90 },
  { title: t('devices.setpoint'), key: 'setpoint_point', width: 110 },
  { title: t('devices.measurement'), key: 'measurement_point', width: 110 },
  { title: t('devices.outputPoint'), key: 'output_point', width: 110 },
  {
    title: t('common.action'), key: 'actions', width: 80,
    render: (row) => h(NButton, { size: 'tiny', type: 'error', tertiary: true, onClick: () => doRemoveControlLoop(row.loop_id) }, () => t('devices.removeLoop')),
  },
])

function stateTagType(state) {
  const map = { RUN: 'success', STARTING: 'info', STOPPING: 'warning', STOP: 'default', ERROR: 'error', MAINTENANCE: 'warning', PROGRAM: 'info' }
  return map[state] || 'default'
}

const qcRules = computed(() => ({
  qcTemplateId: [{ required: true, message: t('devices.pleaseSelectTemplate'), trigger: 'change' }],
  qcDeviceName: [{ required: true, message: t('devices.pleaseEnterDeviceName'), trigger: 'blur' }],
}))

const createRules = computed(() => ({
  id: [{ required: true, message: t('devices.pleaseEnterDeviceId'), trigger: 'blur' }],
  name: [{ required: true, message: t('devices.pleaseEnterDeviceName'), trigger: 'blur' }],
  protocol: [{ required: true, message: t('devices.protocolRequired'), trigger: 'change' }],
}))

const editRules = computed(() => ({
  name: [{ required: true, message: t('devices.pleaseEnterDeviceName'), trigger: 'blur' }],
}))

const batchRules = computed(() => ({
  templateId: [{ required: true, message: t('devices.pleaseSelectTemplate'), trigger: 'change' }],
  namePrefix: [{ required: true, message: t('devices.pleaseEnterNamePrefix'), trigger: 'blur' }],
  idPrefix: [{ required: true, message: t('devices.pleaseEnterIdPrefix'), trigger: 'blur' }],
}))

// FIXED: P3 - Q7: 顶层t()数组改为computed，语言切换后自动刷新
const pipelineSteps = computed(() => [
  { label: t('devices.pipelineAuth'), key: 'auth' },
  { label: t('devices.pipelineRegister'), key: 'register' },
  { label: t('devices.pipelineConnect'), key: 'connect' },
  { label: t('devices.pipelineCollect'), key: 'collect' },
  { label: t('devices.pipelineVerify'), key: 'verify' },
])

// FIXED: P3 - Q7: 顶层t()数组改为computed，语言切换后自动刷新
const pipelineComparisonColumns = computed(() => [
  { title: t('devices.point'), key: 'point', width: 120 },
  { title: t('devices.protoforgeValue'), key: 'protoforge_value', width: 140 },
  { title: t('devices.edgeliteValue'), key: 'edgelite_value', width: 140 },
  {
    title: t('devices.match'), key: 'match', width: 80,
    render: (row) => {
      if (row.match === null || row.match === undefined) return h(NTag, { size: 'tiny', type: 'warning', bordered: false }, () => t('devices.noData'))
      return row.match
        ? h(NTag, { size: 'tiny', type: 'success', bordered: false }, () => t('devices.matched'))
        : h(NTag, { size: 'tiny', type: 'error', bordered: false }, () => t('devices.inconsistent'))
    }
  },
])

const protocolOptions = computed(() => [
  { label: t('common.all'), value: null },
  ...protocols.value.map(p => ({ label: p.display_name, value: p.name })),
])

const templateOptions = computed(() => {
  const list = newDevice.value.protocol
    ? templates.value.filter(t => t.protocol === newDevice.value.protocol)
    : templates.value
  return list.map(t => ({ label: `${t.name} (${t.protocol})`, value: t.id }))
})

const quickTemplateOptions = computed(() => {
  const popularSet = new Set(popularTemplateIds)
  const popularItems = templates.value
    .filter(t => popularSet.has(t.id))
    .map(t => ({ label: `${t.name} (${t.protocol})`, value: t.id }))
  const otherItems = templates.value
    .filter(t => !popularSet.has(t.id))
    .map(t => ({ label: `${t.name} (${t.protocol})`, value: t.id }))
  return [...popularItems, ...otherItems]
})

const qcTemplateName = computed(() => {
  const t = templates.value.find(t => t.id === qcTemplateId.value)
  return t ? t.name : ''
})

const qcTemplatePoints = computed(() => {
  const t = templates.value.find(t => t.id === qcTemplateId.value)
  return t ? (t.points?.length || t.point_count || 0) : 0
})

const filteredDevices = computed(() => {
  if (!filterProtocol.value) return devices.value
  return devices.value.filter(d => d.protocol === filterProtocol.value)
})

const noProtocolRunning = computed(() => protocols.value.length > 0 && protocols.value.every(p => p.status !== 'running'))

const batchMoreOptions = computed(() => [
  { label: t('devices.pushToEdgeLite'), key: 'push' },
  { label: t('devices.verifyPipeline'), key: 'pipeline' },
])

// 优化：创建操作合并为 split button 下拉，消除第二个"更多"
const createOptions = computed(() => [
  { label: t('devices.advancedCreate'), key: 'advanced' },
  { label: t('devices.batchCreate'), key: 'batch' },
])

function onBatchMoreSelect(key) {
  if (key === 'push') batchPushToEdgelite()
  else if (key === 'pipeline') batchVerifyPipeline()
}

function onCreateSelect(key) {
  if (key === 'advanced') openAdvancedCreate()
  else if (key === 'batch') openBatchCreateModal()
}

function goProtocols() { router.push('/protocols') }

// ---------------------------------------------------------------------------
// FIXED(社区反馈 2026-12-24 UX):
// P0-1 设备页协议未启动强提醒：不止"全部未启动"，列出设备实际用到但未启动的协议，
//      就地一键启动（新手忘启动协议服务是最高频卡点）
// ---------------------------------------------------------------------------
const startingNeeded = ref(false)
const stoppedProtocolsInUse = computed(() => {
  const used = new Set(devices.value.map(d => d.protocol).filter(Boolean))
  return protocols.value.filter(p => used.has(p.name) && p.status !== 'running')
})
async function startNeededProtocols() {
  startingNeeded.value = true
  try {
    await api.startAllProtocols()
    message.success(t('devices.protocolsStarted'))
    await loadData()
  } catch (e) { message.error(t('devices.startProtocolFailed') + ': ' + (e.response?.data?.detail || e.message)) }
  finally { startingNeeded.value = false }
}

// P0-3/P2-8: 协议配置下拉人话化 —— word_order 显示 ABCD/CDAB 预设（键值不变），
// 关键字段描述用当前语言显示（后端描述是英文）
const FIELD_DESC_I18N = {
  word_order: 'devices.wordOrderHint',
  slave_id: 'devices.slaveIdHint',
  rack: 'devices.rackHint',
  slot: 'devices.slotHint',
}
function fieldOptionsWithLabels(f) {
  const opts = (f.options || []).map(o => ({ label: String(o), value: o }))
  if (f.key === 'word_order') {
    const labels = { big: t('devices.wordOrderBig'), little: t('devices.wordOrderLittle') }
    opts.forEach(o => { if (labels[o.value]) o.label = labels[o.value] })
  }
  return opts
}
function fieldDescription(f) {
  const key = FIELD_DESC_I18N[f.key]
  return key ? t(key) : f.description
}

async function loadDeviceConfig(protocol) {
  if (!protocol) return { fields: [], defaults: {} }
  try {
    const res = await api.getProtocolDeviceConfig(protocol)
    const defaults = {}
    ;(res.fields || []).forEach(f => { defaults[f.key] = f.default })
    return { fields: res.fields || [], defaults }
  } catch (e) { message.warning(t('devices.loadConfigFailed')); return { fields: [], defaults: {} } }
}

// FIXED: P3 - Q7: 顶层t()数组改为computed，语言切换后自动刷新
const columns = computed(() => [
  { type: 'selection' },
  { title: t('devices.device'), key: 'name', width: 200, minWidth: 160, ellipsis: { tooltip: true }, render: (row) => h('div', {}, [
    h('div', { style: 'font-weight:500' }, row.name || row.id),
    h('div', { style: 'font-size:11px;color:#94a3b8;cursor:pointer', title: t('devices.clickToCopyId'), onClick: (e) => { e.stopPropagation(); navigator.clipboard?.writeText(row.id).then(() => message.success(t('common.copied'))).catch(() => {}) } }, row.id),
  ]) },
  { title: t('devices.protocol'), key: 'protocol', width: 120, render: (row) => h(NTag, { size: 'tiny', type: 'info', bordered: false }, () => protocolLabels[row.protocol] || row.protocol) },
  {
    title: t('devices.status'), key: 'status', width: 100,
    render: (row) => {
      const statusI18nMap = {
        online: t('devices.online'), running: t('devices.running'),
        error: t('devices.error'), stopped: t('devices.stopped'),
        offline: t('devices.offline'), disabled: t('devices.disabled'),
      }
      const statusTypeMap = {
        online: 'success', running: 'success',
        error: 'error', stopped: 'default',
        offline: 'default', disabled: 'default',
      }
      const type = statusTypeMap[row.status] || 'default'
      const label = statusI18nMap[row.status] || row.status || t('devices.offline')
      return h(NTag, { type, size: 'small', bordered: false }, () => label)
    }
  },
  { title: t('devices.points'), key: 'points', width: 70, render: (row) => (row.points || []).length },
      {
        title: t('devices.actions'), key: 'actions', width: 252,
        render: (row) => h(NSpace, { size: 4 }, () => [
          // 测点（图标直显）
          h(NButton, { size: 'tiny', tertiary: true, onClick: () => viewPoints(row.id), title: t('devices.points') }, () => [
            h('svg', { viewBox: '0 0 24 24', width: 14, height: 14, fill: 'none', stroke: 'currentColor', 'stroke-width': 2 }, [
              h('circle', { cx: 12, cy: 12, r: 3 }),
              h('circle', { cx: 12, cy: 12, r: 9, opacity: 0.3 }),
            ])
          ]),
          // FIXED: 行内快速写值 —— 原流程需打开详情弹窗再找“快速写入”面板，
          // 新手不知道写入在哪（用户实测反馈），现在一步直达
          h(NButton, { size: 'tiny', type: 'success', secondary: true, onClick: () => openQuickWrite(row), title: t('devices.quickWrite') }, () => [
            h('svg', { viewBox: '0 0 24 24', width: 14, height: 14, fill: 'none', stroke: 'currentColor', 'stroke-width': 2 }, [
              h('path', { d: 'M12 20h9' }),
              h('path', { d: 'M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z' }),
            ])
          ]),
      // 启停（图标直显，颜色区分破坏性）
      row.status === 'online' || row.status === 'running'
        ? h(NButton, { size: 'tiny', type: 'warning', secondary: true, loading: togglingIds.value.has(row.id), onClick: () => toggleDevice(row.id, 'stop'), title: t('common.stop') }, () => [
            h('svg', { viewBox: '0 0 24 24', width: 14, height: 14, fill: 'none', stroke: 'currentColor', 'stroke-width': 2 }, [
              h('rect', { x: 6, y: 4, width: 4, height: 16 }),
              h('rect', { x: 14, y: 4, width: 4, height: 16 }),
            ])
          ])
        : h(NButton, { size: 'tiny', type: 'primary', secondary: true, loading: togglingIds.value.has(row.id), onClick: () => toggleDevice(row.id, 'start'), title: t('common.start') }, () => [
            h('svg', { viewBox: '0 0 24 24', width: 14, height: 14, fill: 'none', stroke: 'currentColor', 'stroke-width': 2 }, [
              h('polygon', { points: '5 3 19 12 5 21 5 3' })
            ])
          ]),
      // 编辑（图标直显，高频操作不再隐藏）
      h(NButton, { size: 'tiny', tertiary: true, onClick: () => openEditDevice(row), title: t('common.edit') }, () => [
        h('svg', { viewBox: '0 0 24 24', width: 14, height: 14, fill: 'none', stroke: 'currentColor', 'stroke-width': 2 }, [
          h('path', { d: 'M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7 M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z' })
        ])
      ]),
      // 删除（图标直显，高频操作不再隐藏）
      h(NButton, { size: 'tiny', tertiary: true, onClick: () => confirmDeleteDevice(row), title: t('common.delete') }, () => [
        h('svg', { viewBox: '0 0 24 24', width: 14, height: 14, fill: 'none', stroke: 'currentColor', 'stroke-width': 2 }, [
          h('polyline', { points: '3 6 5 6 21 6' }),
          h('path', { d: 'M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2' })
        ])
      ]),
      // 更多：仅保留低频的指南/链路验证
      h(NDropdown, {
        trigger: 'click',
        options: [
          { label: t('devices.deviceDetail'), key: 'detail' },
          { label: t('devices.guide'), key: 'guide' },
          { label: t('devices.pipeline'), key: 'pipeline' },
          { label: t('devices.clone'), key: 'clone' },
          { label: t('devices.batchClone'), key: 'batchClone' },
        ],
        onSelect: (key) => {
          if (key === 'detail') openDeviceDetail(row.id)
          else if (key === 'guide') showGuide(row.id)
          else if (key === 'pipeline') openPipelineVerify(row.id)
          else if (key === 'clone') simpleCloneDevice(row)
          else if (key === 'batchClone') openBatchClone(row)
        },
      }, () => h(NButton, { size: 'tiny', tertiary: true, title: t('common.more') }, () => [
        h('svg', { viewBox: '0 0 24 24', width: 14, height: 14, fill: 'none', stroke: 'currentColor', 'stroke-width': 2 }, [
          h('circle', { cx: 12, cy: 12, r: 1 }),
          h('circle', { cx: 19, cy: 12, r: 1 }),
          h('circle', { cx: 5, cy: 12, r: 1 }),
        ])
      ])),
    ])
  },
])

// FIXED: P3 - Q7: 顶层t()数组改为computed，语言切换后自动刷新
const pointColumns = computed(() => [
  { title: t('devices.name'), key: 'name', width: 160, ellipsis: { tooltip: true } },
  // FIXED: 展示每个点位对应的存储区地址（多字节重叠问题从界面上一眼可见）
  { title: t('common.address'), key: 'address', width: 160, ellipsis: { tooltip: true }, render: (row) => pointAddressMap.value[row.name] ?? '-' },
  { title: t('devices.value'), key: 'value', width: 140, render: (row) => {
    const v = row.value
    if (v === null || v === undefined) return '-'
    if (typeof v === 'boolean') return v ? 'true' : 'false'
    if (typeof v === 'number' && isNaN(v)) return '-'
    if (typeof v === 'number') {
      // float32 精度有限，显示时保留合理小数位避免长尾（如 25.498046875）
      const abs = Math.abs(v)
      if (abs === 0) return '0'
      if (abs < 0.001) return v.toExponential(4)
      if (abs < 1) return parseFloat(v.toFixed(6)).toString()
      if (abs < 100) return parseFloat(v.toFixed(4)).toString()
      return parseFloat(v.toFixed(2)).toString()
    }
    return String(v)
  } },
  { title: t('devices.time'), key: 'timestamp', width: 180, render: (row) => row.timestamp ? formatDate(row.timestamp) : '-' },
  { title: t('devices.quality'), key: 'quality', width: 80 },
])

// 设备编辑模态框中的测点编辑列
const devDataTypeOptions = computed(() => _dataTypeOptions.map(o => ({ ...o, label: t(o.label) })))
const devGeneratorOptions = computed(() => _generatorTypeOptions.map(o => ({ ...o, label: t(o.label) })))
const devAccessModeOptions = computed(() => _accessModeOptions.map(o => ({ ...o, label: t(o.label) })))
const devGenConfigSchema = _generatorConfigSchema

// 设备编辑：生成器配置参数展开渲染
function renderDevGenConfigExpand(row) {
  const genType = row.generator_type || 'random'
  const params = devGenConfigSchema[genType] || []
  if (params.length === 0) return h('span', { style: 'color:#999;padding:8px' }, t('common.noConfigurableParams'))
  if (!row.generator_config) row.generator_config = {}
  return h('div', { style: 'padding:8px 16px;display:flex;flex-wrap:wrap;gap:12px;align-items:center' }, [
    h('span', { style: 'font-weight:600;color:#666' }, t('common.generatorConfig') + ':'),
    ...params.map(param => {
      const val = row.generator_config[param.key] ?? param.default
      if (param.type === 'boolean') {
        return h('label', { style: 'display:flex;align-items:center;gap:4px;font-size:13px' }, [
          t('common.' + param.label),
          h(NSelect, {
            size: 'tiny',
            style: 'width:80px',
            value: val ? 'true' : 'false',
            options: [{ label: t('common.true'), value: 'true' }, { label: t('common.false'), value: 'false' }],
            onUpdateValue: (v) => { row.generator_config[param.key] = v === 'true' },
          }),
        ])
      }
      if (param.type === 'text') {
        return h('label', { style: 'display:flex;align-items:center;gap:4px;font-size:13px' }, [
          t('common.' + param.label),
          h(NInput, {
            size: 'tiny',
            style: 'width:200px',
            value: String(val || ''),
            onUpdateValue: (v) => { row.generator_config[param.key] = v },
          }),
        ])
      }
      return h('label', { style: 'display:flex;align-items:center;gap:4px;font-size:13px' }, [
        t('common.' + param.label),
        h(NInputNumber, {
          size: 'tiny',
          style: 'width:90px',
          value: Number(val) || 0,
          onUpdateValue: (v) => { row.generator_config[param.key] = v },
        }),
      ])
    }),
  ])
}

function makeDevEditRenderer(key, Component, placeholder) {
  return (_row, idx) => h(Component, {
    value: editDevice.value.points?.[idx]?.[key],
    size: 'tiny',
    placeholder: placeholder || key,
    style: 'width:100%',
    onUpdateValue: (v) => { const p = editDevice.value.points?.[idx]; if (p) p[key] = v },
  })
}

// FIXED(v1.6.40): 地址语义按协议差异化 —— AB/CIP 按标签名寻址（如 point_1），
// Modbus/汇川按寄存器号（如 40001），三菱按软元件（如 D100）。
// 实测用户在 AB 设备里把地址习惯性填成数字 0，导致按名寻址的客户端全 miss。
const devAddressPlaceholder = computed(() => {
  const proto = (editDevice.value.protocol || '').toLowerCase()
  if (proto === 'ab') return t('devices.addressPlaceholderAB')
  if (['mitsubishi', 'mc', 'yaskawa', 'keyence', 'panasonic', 'fatek'].includes(proto)) return t('devices.addressPlaceholderMitsubishi')
  if (['modbus_tcp', 'modbus_rtu', 'modbus', 'inovance', 'delta', 'xinje'].includes(proto)) return t('devices.addressPlaceholderModbus')
  return ''
})

function makeDevSelectRenderer(key, options) {
  return (_row, idx) => h(NSelect, {
    value: editDevice.value.points?.[idx]?.[key],
    size: 'tiny',
    options: unref(options),
    consistentMenuWidth: false, // FIXED: 菜单宽度不再跟随触发器，避免"UIN.../FLO..."选项截断
    style: 'width:100%',
    onUpdateValue: (v) => { const p = editDevice.value.points?.[idx]; if (p) p[key] = v },
  })
}

// 位枚举值映射编辑：JSON 文本（{"0":"停机","1":"运行"}），非法 JSON 保留旧值
function makeDevValueMapRenderer() {
  return (_row, idx) => {
    const p = editDevice.value.points?.[idx]
    const vm = p?.value_map
    const text = vm && Object.keys(vm).length ? JSON.stringify(vm) : ''
    return h(NInput, {
      value: text,
      size: 'tiny',
      placeholder: '{"0":"OFF","1":"ON"}',
      style: 'width:100%',
      onUpdateValue: (v) => {
        if (!p) return
        const s = String(v).trim()
        if (!s) { p.value_map = {}; return }
        try {
          const parsed = JSON.parse(s)
          if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) p.value_map = parsed
        } catch { /* 非法 JSON 保留旧值 */ }
      },
    })
  }
}

const editDevicePointColumns = computed(() => [
  { type: 'expand', renderExpand: renderDevGenConfigExpand },
  { title: t('common.name'), key: 'name', width: 110, render: makeDevEditRenderer('name', NInput) },
  { title: t('common.address'), key: 'address', width: 170, render: makeDevEditRenderer('address', NInput, devAddressPlaceholder.value) },  // FIXED: 80 太窄，HTTP 路径类地址（如 /sensor/temperature）被截断；占位符按协议差异化
  { title: t('common.dataType'), key: 'data_type', width: 100, render: makeDevSelectRenderer('data_type', devDataTypeOptions) },
  { title: t('common.accessMode'), key: 'access', width: 90, render: makeDevSelectRenderer('access', devAccessModeOptions) },
  { title: t('common.generator'), key: 'generator_type', width: 100, render: makeDevSelectRenderer('generator_type', devGeneratorOptions) },
  { title: t('common.genInterval'), key: 'gen_interval', width: 100, render: makeDevEditRenderer('gen_interval', NInputNumber) },
  { title: t('common.minValue'), key: 'min_value', width: 110, render: makeDevEditRenderer('min_value', NInputNumber) },
  { title: t('common.maxValue'), key: 'max_value', width: 110, render: makeDevEditRenderer('max_value', NInputNumber) },
  { title: t('common.fixedValue'), key: 'fixed_value', width: 90, render: makeDevEditRenderer('fixed_value', NInput) },
  { title: t('common.scaleFactor'), key: 'scale_factor', width: 100, render: makeDevEditRenderer('scale_factor', NInputNumber) },
  { title: t('common.scaleOffset'), key: 'scale_offset', width: 100, render: makeDevEditRenderer('scale_offset', NInputNumber) },
  { title: t('common.valueMap'), key: 'value_map', width: 170, render: makeDevValueMapRenderer() },
  { title: t('common.unit'), key: 'unit', width: 70, render: makeDevEditRenderer('unit', NInput) },
  { title: t('common.description'), key: 'description', width: 100, render: makeDevEditRenderer('description', NInput) },
  { title: t('common.action'), key: 'actions', width: 60, render: (_row, idx) => h(NButton, { size: 'tiny', type: 'error', onClick: () => editDevice.value.points.splice(idx, 1) }, () => t('common.delete')) },
])

function addEditDevicePoint() {
  if (!editDevice.value.points) editDevice.value.points = []
  // FIXED(v1.6.40): 新增点位的默认地址按协议差异化 —— AB/CIP 按标签名寻址，
  // 默认地址直接用点名（与名称一致，客户端按名读即命中）；否则沿用原有的
  // Modbus 寄存器避让逻辑（实测 AB 设备默认寄存器地址误导用户填数字）
  const proto = (editDevice.value.protocol || '').toLowerCase()
  const name = nextPointName(editDevice.value.points)
  const address = proto === 'ab' ? name : nextFreeModbusAddress(editDevice.value.points, 'float32')
  // 默认地址自动避开已占用寄存器（多字节类型占多个，与后端重叠校验规则一致），
  // 否则保存时会被 400 "检测到同设备点位地址重叠" 拦截，表现为"更新失败"
  editDevice.value.points.push({ name, address, data_type: 'float32', access: 'rw', generator_type: 'random', gen_interval: 0, min_value: 0, max_value: 100, fixed_value: null, unit: '', description: '', generator_config: {}, scale_factor: 1.0, scale_offset: 0.0, value_map: {} })
}

async function simpleCloneDevice(row) {
  try {
    const res = await api.cloneDevice(row.id, { new_name: `${row.name}-${Date.now().toString(36).slice(-4)}` })
    message.success(t('devices.cloneSuccess', { name: res?.name || res?.id || row.id }))
    await loadData()
  } catch (e) {
    message.error(t('devices.cloneFailed') + ': ' + (e.response?.data?.detail || e.message))
  }
}

// ========== 批量添加测点（UX） ==========
const showBatchPointsModal = ref(false)
const batchPointsLoading = ref(false)
const batchPointsForm = ref({ namePrefix: 'point', startIndex: 1, count: 10, addressBase: '', dataType: 'float32', access: 'rw', generatorType: 'random' })

const batchPointsDataTypeOptions = computed(() => _dataTypeOptions.map(o => ({ label: t(o.label), value: o.value })))
const batchPointsAccessOptions = computed(() => _accessModeOptions.map(o => ({ label: t(o.label), value: o.value })))
const batchPointsGeneratorOptions = computed(() => _generatorTypeOptions.map(o => ({ label: t(o.label), value: o.value })))

function openBatchAddPoints() {
  batchPointsForm.value = {
    namePrefix: 'point',
    startIndex: (editDevice.value.points || []).length + 1,
    count: 10,
    addressBase: nextFreeModbusAddress(editDevice.value.points || [], 'float32'),
    dataType: 'float32', access: 'rw', generatorType: 'random',
  }
  showBatchPointsModal.value = true
}

function _splitAddressTail(addr) {
  const m = /^([A-Za-z]*)(\d+)$/.exec(String(addr || '').trim())
  return m ? [m[1], parseInt(m[2], 10)] : null
}

async function confirmBatchAddPoints() {
  const f = batchPointsForm.value
  if (!f.namePrefix || !(f.count >= 1) || f.count > 1000) { message.warning(t('devices.batchPointsInvalid')); return }
  const base = _splitAddressTail(f.addressBase)
  if (!base) { message.warning(t('devices.batchPointsInvalidAddress')); return }
  if (!editDevice.value.points) editDevice.value.points = []
  batchPointsLoading.value = true
  try {
    for (let i = 0; i < f.count; i++) {
      editDevice.value.points.push({
        name: `${f.namePrefix}${f.startIndex + i}`,
        address: `${base[0]}${base[1] + i}`,
        data_type: f.dataType,
        access: f.access,
        generator_type: f.generatorType,
        gen_interval: 0,
        min_value: 0, max_value: 100, fixed_value: null,
        unit: '', description: '', generator_config: {},
      })
    }
    message.success(t('devices.batchPointsAdded', { n: f.count }))
    showBatchPointsModal.value = false
  } finally { batchPointsLoading.value = false }
}

// ========== 批量克隆（UX） ==========
const showBatchCloneModal = ref(false)
const batchCloneLoading = ref(false)
const batchCloneDevice = ref(null)
const batchCloneForm = ref({ count: 3, namePattern: '{name}-{n}', incrementStation: false, stationStart: 2, offsetAddresses: false, addressOffset: 100 })

function openBatchClone(row) {
  batchCloneDevice.value = row
  batchCloneForm.value = { count: 3, namePattern: `${row.name}-{n}`, incrementStation: false, stationStart: 2, offsetAddresses: false, addressOffset: 100 }
  showBatchCloneModal.value = true
}

async function confirmBatchClone() {
  const row = batchCloneDevice.value
  const f = batchCloneForm.value
  const n = Math.min(Math.max(parseInt(f.count) || 1, 1), 50)
  batchCloneLoading.value = true
  let ok = 0, fail = 0
  try {
    const src = await api.getDevice(row.id)
    for (let i = 1; i <= n; i++) {
      try {
        const cfg = JSON.parse(JSON.stringify(src))
        cfg.id = `${(src.id || 'device')}-${Date.now().toString(36)}-${i}`
        cfg.name = String(f.namePattern || '{name}-{n}').replaceAll('{name}', src.name || '').replaceAll('{n}', String(i))
        const pc = cfg.protocol_config = { ...(src.protocol_config || {}) }
        if (f.incrementStation) {
          for (const k of ['slave_id', 'station_number', 'unit_id']) {
            if (typeof pc[k] === 'number') pc[k] = Math.min(247, (parseInt(f.stationStart, 10) || 2) + i - 1)
          }
        }
        if (f.offsetAddresses && Number(f.addressOffset) > 0 && Array.isArray(cfg.points)) {
          const off = Number(f.addressOffset) * i
          cfg.points = cfg.points.map(p => {
            const parts = _splitAddressTail(p.address)
            return parts ? { ...p, address: `${parts[0]}${parts[1] + off}` } : p
          })
        }
        await api.createDevice(cfg)
        ok++
      } catch (e) { fail++ }
    }
    if (fail === 0) message.success(t('devices.batchCloneDone', { ok }))
    else message.warning(t('devices.batchClonePartial', { ok, fail }))
    showBatchCloneModal.value = false
    await loadData()
  } finally { batchCloneLoading.value = false }
}

// ========== 调试 Force / 值快照（UX） ==========
const forcedPoints = ref({})
const forceLoading = ref(false)
const restoreLoading = ref(false)
const hasSnapshot = ref(false)

function _snapshotKey(id) { return `pf_snapshot_${id}` }

async function refreshForces() {
  if (!currentViewDeviceId.value) return
  try { forcedPoints.value = await api.listForcedPoints(currentViewDeviceId.value) } catch { /* 静默 */ }
}

async function forcePointQuick() {
  if (!currentViewDeviceId.value || !writePointName.value) { message.warning(t('devices.pleaseSelectPoint')); return }
  forceLoading.value = true
  try {
    const dt = currentPoints.value.find(p => p.name === writePointName.value)?.data_type || ''
    let value = String(writePointValue.value ?? '').trim()
    if (dt === 'bool') value = ['true', '1', 'on', 'yes'].includes(value.toLowerCase())
    else if (['int16', 'int32', 'uint16', 'uint32'].includes(dt)) value = parseInt(value, 10)
    else if (['float32', 'float64'].includes(dt)) value = parseFloat(value)
    await api.forcePoint(currentViewDeviceId.value, writePointName.value, value)
    message.success(t('devices.forceSuccess', { name: writePointName.value }))
    await refreshForces()
    const res = await api.getDevicePoints(currentViewDeviceId.value)
    currentPoints.value = Array.isArray(res?.points) ? res.points : []
  } catch (e) {
    message.error(t('devices.forceFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally { forceLoading.value = false }
}

async function releaseForceQuick() {
  if (!currentViewDeviceId.value || !writePointName.value) { message.warning(t('devices.pleaseSelectPoint')); return }
  forceLoading.value = true
  try {
    await api.forcePoint(currentViewDeviceId.value, writePointName.value, null)
    message.success(t('devices.forceReleased', { name: writePointName.value }))
    await refreshForces()
  } catch (e) {
    message.error(t('devices.forceFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally { forceLoading.value = false }
}

function snapshotValues() {
  if (!currentViewDeviceId.value) return
  const snap = { time: Date.now(), values: currentPoints.value.map(p => ({ name: p.name, value: p.value })) }
  try {
    localStorage.setItem(_snapshotKey(currentViewDeviceId.value), JSON.stringify(snap))
    hasSnapshot.value = true
    message.success(t('devices.snapshotSaved', { n: snap.values.length }))
  } catch (e) { message.error(t('devices.forceFailed') + ': ' + e.message) }
}

async function restoreSnapshot() {
  if (!currentViewDeviceId.value) return
  const raw = localStorage.getItem(_snapshotKey(currentViewDeviceId.value))
  if (!raw) { message.warning(t('devices.noSnapshot')); return }
  restoreLoading.value = true
  try {
    const snap = JSON.parse(raw)
    let ok = 0
    for (const p of snap.values || []) {
      try { await api.writeDevicePoint(currentViewDeviceId.value, p.name, p.value); ok++ } catch { /* 单点失败继续 */ }
    }
    message.success(t('devices.snapshotRestored', { ok }))
    const res = await api.getDevicePoints(currentViewDeviceId.value)
    currentPoints.value = Array.isArray(res?.points) ? res.points : []
  } finally { restoreLoading.value = false }
}

function openQuickCreate() {
  qcTemplateId.value = null; qcDeviceName.value = ''
  qcProtocolConfig.value = {}; qcDeviceConfigFields.value = []; qcProtocol.value = ''
  showQuickCreateModal.value = true
}

// 优化：选择模板时自动加载协议配置，替代原来的多步向导
async function onQcTemplateChange(templateId) {
  if (!templateId) {
    qcDeviceConfigFields.value = []
    qcProtocolConfig.value = {}
    qcProtocol.value = ''
    return
  }
  const tmpl = templates.value.find(t => t.id === templateId)
  if (tmpl && tmpl.protocol && tmpl.protocol !== qcProtocol.value) {
    qcProtocol.value = tmpl.protocol
    const { fields, defaults } = await loadDeviceConfig(tmpl.protocol)
    qcDeviceConfigFields.value = fields
    qcProtocolConfig.value = defaults
  }
}

async function doQuickCreate() {
  try {
    await qcFormRef.value?.validate()
  } catch { return }
  qcLoading.value = true
  try {
    await api.quickCreateDevice(qcTemplateId.value, qcDeviceName.value, null, qcProtocolConfig.value)
    message.success(t('devices.deviceCreatedAndStarted', { name: qcDeviceName.value }))
    showQuickCreateModal.value = false
    await loadData()
  } catch (e) {
    message.error(t('devices.createFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally { qcLoading.value = false }
}

function openAdvancedCreate() {
  newDevice.value = { id: '', name: '', protocol: defaultProtocol, points: [] }
  advancedProtocolConfig.value = {}; advancedConfigFields.value = []
  selectedTemplate.value = null
  showCreateModal.value = true
}

async function onAdvancedProtocolChange(protocol) {
  selectedTemplate.value = null
  const { fields, defaults } = await loadDeviceConfig(protocol)
  advancedConfigFields.value = fields
  advancedProtocolConfig.value = defaults
}

async function loadData() {
  dataLoading.value = true
  try {
    const results = await Promise.allSettled([
      api.getDevices(),
      api.getProtocols(),
      api.getTemplates()
    ])
    devices.value = results[0].status === 'fulfilled' ? (results[0].value || []) : []
    protocols.value = results[1].status === 'fulfilled' ? (results[1].value || []) : []
    templates.value = results[2].status === 'fulfilled' ? (results[2].value || []) : []
    const failedIdx = results.map((r, i) => r.status === 'rejected' ? i : -1).filter(i => i >= 0)
    if (failedIdx.length > 0) {
      const names = [t('devices.device'), t('devices.protocol'), t('devices.template')]
    message.warning(t('devices.partialLoadFailed', { items: failedIdx.map(i => names[i]).join(t('common.separator')) }))
    }
  } catch (e) { message.error(t('devices.loadDataFailed') + ': ' + (e.response?.data?.detail || e.message)) }
  finally { dataLoading.value = false }
}

async function exportCSV() {
  csvLoading.value = true
  try {
    const blob = await api.exportDevicesCSV(filterProtocol.value)
    const url = window.URL.createObjectURL(new Blob([blob], { type: 'text/csv' }))
    const link = document.createElement('a')
    link.href = url
    link.download = 'protoforge_devices.csv'
    link.click()
    window.URL.revokeObjectURL(url)
    message.success(t('devices.csvExported'))
  } catch (e) {
    message.error(t('devices.csvExportFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally {
    csvLoading.value = false
  }
}

async function importCSV() {
  if (!csvText.value.trim()) {
    message.warning(t('devices.csvEmpty'))
    return
  }
  csvLoading.value = true
  try {
    const res = await api.importDevicesCSV(csvText.value, '', csvAutoStart.value)
    message.success(t('devices.csvImported') + `: ${res.created} ${t('devices.created')}`)
    showCSVImport.value = false
    csvText.value = ''
    await loadData()
  } catch (e) {
    message.error(t('devices.csvImportFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally {
    csvLoading.value = false
  }
}

function handleCSVFileUpload(e) {
  const file = e.target.files[0]
  if (!file) return
  const reader = new FileReader()
  reader.onload = (ev) => {
    csvText.value = ev.target.result
  }
  reader.readAsText(file)
}

async function batchStart() {
  dialog.info({
    title: t('devices.confirmBatchStart'),
    content: t('devices.confirmBatchStartDesc', { count: selectedIds.value.length }),
    positiveText: t('common.start'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      batchLoading.value = true
      try {
        const res = await api.batchStartDevices(selectedIds.value)
        const ok = res.started || 0
        const fail = res.errors?.length || 0
        await loadData()
        selectedIds.value = []  // FIXED: W12 - clear selection after loadData succeeds
        message.success(t('devices.batchStarted', { ok, fail }))
      } catch (e) {
        message.error(t('devices.batchStartFailed') + ': ' + (e.response?.data?.detail || e.message))
      } finally { batchLoading.value = false }
    }
  })
}

async function batchStop() {
  dialog.warning({
    title: t('devices.confirmBatchStop'),
    content: t('devices.confirmBatchStopDesc', { count: selectedIds.value.length }),
    positiveText: t('common.stop'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      batchLoading.value = true
      try {
        const res = await api.batchStopDevices(selectedIds.value)
        const ok = res.stopped || 0
        const fail = res.errors?.length || 0
        await loadData()
        selectedIds.value = []  // FIXED: W12 - clear selection after loadData succeeds
        message.success(t('devices.batchStopped', { ok, fail }))
      } catch (e) {
        message.error(t('devices.batchStopFailed') + ': ' + (e.response?.data?.detail || e.message))
      } finally { batchLoading.value = false }
    }
  })
}

async function batchDelete() {
  dialog.warning({
    title: t('devices.confirmBatchDelete'),
    content: t('devices.confirmBatchDeleteDesc', { count: selectedIds.value.length }),
    positiveText: t('common.delete'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      batchLoading.value = true
      try {
        const res = await api.batchDeleteDevices(selectedIds.value)
        const ok = res.deleted || 0
        const fail = res.errors?.length || 0
        await loadData()
        selectedIds.value = []  // FIXED: W12 - clear selection after loadData succeeds
        message.success(t('devices.batchDeleted', { ok, fail }))
      } catch (e) {
        message.error(t('devices.batchDeleteFailed') + ': ' + (e.response?.data?.detail || e.message))
      } finally { batchLoading.value = false }
    }
  })
}

async function startAllDevices() {
  const toStart = filteredDevices.value.filter(d => d.status !== 'online' && d.status !== 'running')
  if (!toStart.length) { message.info(t('devices.allDevicesRunning')); return }
  dialog.warning({
    title: t('devices.confirmStartAll'),
    content: t('devices.confirmStartAllDesc', { count: toStart.length }),
    positiveText: t('common.start'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      batchLoading.value = true
      try {
        const results = await Promise.allSettled(toStart.map(dev => api.startDevice(dev.id)))
        let ok = 0, fail = 0
        results.forEach((r, i) => {
          if (r.status === 'fulfilled') ok++
          else { fail++; message.warning(t('devices.deviceStartFailed', { id: toStart[i].id, error: r.reason?.response?.data?.detail || r.reason?.message || t('common.unknownError') })) }
        })
        if (fail > 0) { message.warning(t('devices.startedWithFailures', { ok, fail })) } else { message.success(t('devices.startedCount', { ok })) }
        await loadData()  // FIXED: await loadData to prevent stale data display
      } finally { batchLoading.value = false }
    }
  })
}

async function stopAllDevices() {
  const toStop = filteredDevices.value.filter(d => d.status === 'online' || d.status === 'running')
  if (!toStop.length) { message.info(t('devices.noRunningDevices')); return }
  dialog.warning({
    title: t('devices.confirmStopAll'),
    content: t('devices.confirmStopAllDesc', { count: toStop.length }),
    positiveText: t('common.stop'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      batchLoading.value = true
      try {
        const results = await Promise.allSettled(toStop.map(dev => api.stopDevice(dev.id)))
        let ok = 0, fail = 0
        results.forEach((r, i) => {
          if (r.status === 'fulfilled') ok++
          else { fail++; message.warning(t('devices.deviceStopFailed', { id: toStop[i].id, error: r.reason?.response?.data?.detail || r.reason?.message || t('common.unknownError') })) }
        })
        if (fail > 0) { message.warning(t('devices.stoppedWithFailures', { ok, fail })) } else { message.success(t('devices.stoppedCount', { ok })) }
        await loadData()  // FIXED: was not awaited, could cause race condition
      } finally { batchLoading.value = false }
    }
  })
}

async function batchPushToEdgelite() {
  dialog.info({
    title: t('devices.confirmBatchPush'),
    content: t('devices.confirmBatchPushDesc', { count: selectedIds.value.length }),
    positiveText: t('devices.push'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      pushLoading.value = true
      try {
        let ok = 0, fail = 0, skip = 0, unsupported = 0, notConfigured = 0
        const results = await Promise.allSettled(selectedIds.value.map(id => api.pushToEdgelite(id)))
        results.forEach((r) => {
          if (r.status === 'rejected') { fail++; return }
          const res = r.value
          if (res.skipped) {
            const reason = res.reason || ''
            if (res.error_type === 'unsupported' || reason.includes('not supported') || reason.includes('NOT_SUPPORTED')) { unsupported++ }
            else if (res.error_type === 'not_configured') { notConfigured++ }
            else { skip++ }
          } else if (res.ok) { ok++ }
          else { fail++ }
        })

        // 优化：统一为一条汇总消息，避免多消息轰炸
        const parts = []
        if (ok) parts.push(t('devices.pushSuccessCount', { count: ok }))
        if (notConfigured + skip) parts.push(t('devices.edgeliteNotConfiguredCount', { count: notConfigured + skip }))
        if (unsupported) parts.push(t('devices.protocolUnsupportedCount', { count: unsupported }))
        if (fail) parts.push(t('devices.failedCount', { count: fail }))
        const msg = parts.join(t('common.separator')) || t('devices.noOperation')
        if (fail > 0 && ok === 0) message.error(msg)
        else if (fail > 0 || notConfigured > 0) message.warning(msg)
        else message.success(msg)

        await loadData()
        selectedIds.value = []
      } finally { pushLoading.value = false }
    }
  })
}

async function createDevice() {
  try {
    await createFormRef.value?.validate()
  } catch { return }
  creating.value = true
  try {
    let config = { ...newDevice.value, points: [], protocol_config: advancedProtocolConfig.value }
    if (newDevice.value.protocol === 'modbus_rtu') {
      // FIXED(v1.16.3): 创建路径同样按 mode 归一化，消除双 mode 字段歧义
      config.protocol_config = normalizeModbusRtuConfig(config.protocol_config)
    }
    if (selectedTemplate.value) {
      const tmplRes = await api.getTemplate(selectedTemplate.value)
      config.points = tmplRes?.points || []; config.protocol = tmplRes?.protocol || config.protocol
    }
    if (!config.points.length) config.points = [{ ...defaultPointConfig }]
    await api.createDevice(config)
    showCreateModal.value = false
    newDevice.value = { id: '', name: '', protocol: defaultProtocol, points: [] }
    selectedTemplate.value = null
    message.success(t('devices.deviceCreated'))
    await loadData()
  } catch (e) { message.error(t('devices.createFailed') + ': ' + (e.response?.data?.detail || e.message)) }
  finally { creating.value = false }
}

async function openEditDevice(row) {
  try {
    const config = await api.getDeviceConfig(row.id)
    editDevice.value = {
      id: config.id, name: config.name, protocol: config.protocol,
      protocol_config: config.protocol_config || {},
      points: (config.points || []).map(p => ({
        name: p.name || '',
        address: p.address || '0',
        data_type: p.data_type || 'float32',
        access: p.access || 'rw',
        generator_type: p.generator_type || 'random',
        gen_interval: p.gen_interval ?? 0,
        min_value: p.min_value ?? 0,
        max_value: p.max_value ?? 100,
        fixed_value: p.fixed_value ?? null,
        unit: p.unit || '',
        description: p.description || '',
        generator_config: p.generator_config || {},
        scale_factor: p.scale_factor ?? 1.0,
        scale_offset: p.scale_offset ?? 0.0,
        value_map: p.value_map || {},
      })),
    }
    const { fields, defaults } = await loadDeviceConfig(row.protocol)
    editConfigFields.value = fields
    editConfigDefaults = { ...(defaults || {}) }
    // FIXED(用户实测 v1.6.31): 编辑弹窗不再把 defaults 预填进待保存对象 —— 此前
    // {...defaults, ...protocol_config} 会把 schema/usage 默认值（如 http api_prefix
    // 的 /api/v1）固化进 protocol_config 一起保存，与后端创建时的兜底值（/api/{id}）
    // 不一致，导致编辑后原 URL 全部 404。改为仅回显设备已有配置，未设置的字段用
    // placeholder 提示默认值，不设置则保持缺省由后端兑底。
    editOriginalProtocolConfig = { ...(config.protocol_config || {}) }
    editProtocolConfig.value = { ...(config.protocol_config || {}) }
    showEditModal.value = true
  } catch (e) {
    message.error(t('devices.getConfigFailed') + ': ' + (e.response?.data?.detail || e.message))
  }
}

// FIXED(v1.16.3): modbus_rtu 三模式（serial/tcp_bridge/rtu_over_tcp）字段互斥——
// 切换 Link Mode 后旧模式的端口字段残留在 protocol_config 里，会造成
// "表单显示 rtu_over_tcp:5022 实际监听 tcp_bridge:5021" 的配置歧义
// （群友实测：工具连 5022 被拒，从站其实监听在 5021）。
function normalizeModbusRtuConfig(config) {
  const mode = String(config.mode || 'serial').toLowerCase()
  const out = { mode }
  for (const [k, v] of Object.entries(config)) {
    if (k === 'mode') continue
    const isRtuTcpField = k === 'rtu_over_tcp_port'
    const isBridgeField = k === 'tcp_bridge_port'
    const isSerialField = ['baudrate', 'parity', 'stopbits', 'bytesize', 'port'].includes(k)
    if (mode === 'rtu_over_tcp' && isRtuTcpField) out[k] = v
    else if (mode === 'tcp_bridge' && isBridgeField) out[k] = v
    else if (mode !== 'rtu_over_tcp' && mode !== 'tcp_bridge' && isSerialField) out[k] = v
    else if (!isRtuTcpField && !isBridgeField && !isSerialField) out[k] = v  // 无关键（edgelite_url 等）保留
  }
  return out
}

async function saveEditDevice() {
  try {
    await editFormRef.value?.validate()
  } catch { return }
  saving.value = true
  try {
    // FIXED(用户实测 v1.6.31): 丢弃与默认值相同且原配置中不存在的键，避免默认值被固化；
    // 用户手动改成与默认值相同的值也一并丢弃（与后端兑底语义一致，无副作用）
    const saved = {}
    for (const [k, v] of Object.entries(editProtocolConfig.value || {})) {
      const wasOriginal = Object.prototype.hasOwnProperty.call(editOriginalProtocolConfig, k)
      const isDefaultPreset = Object.prototype.hasOwnProperty.call(editConfigDefaults, k) && editConfigDefaults[k] === v
      if (isDefaultPreset && !wasOriginal) continue
      saved[k] = v
    }
    const normalized = editDevice.value.protocol === 'modbus_rtu'
      ? normalizeModbusRtuConfig(saved) : saved
    await api.updateDevice(editDevice.value.id, {
      id: editDevice.value.id, name: editDevice.value.name,
      protocol: editDevice.value.protocol, points: editDevice.value.points || [],
      protocol_config: normalized,
    })
    showEditModal.value = false
    message.success(t('devices.deviceUpdated'))
    const protoConfig = editProtocolConfig.value || {}
    if (protoConfig.edgelite_url) {
      message.info(t('devices.edgeliteConfigDetected'))
    }
    await loadData()
  } catch (e) { message.error(t('devices.updateFailed') + ': ' + (e.response?.data?.detail || e.message)) }
  finally { saving.value = false }
}

// 优化：单设备启停均不弹确认（用按钮颜色传达破坏性），批量操作保留确认
async function toggleDevice(id, action) {
  togglingIds.value.add(id)
  try {
    if (action === 'stop') {
      await api.stopDevice(id)
      message.success(t('devices.deviceStopped'))
    } else {
      await api.startDevice(id)
      message.success(t('devices.deviceStarted'))
    }
    await loadData()
  } catch (e) {
    message.error((action === 'stop' ? t('devices.stopFailed') : t('devices.startFailed')) + ': ' + (e.response?.data?.detail || e.message))
  } finally { togglingIds.value.delete(id) }
}

function confirmDeleteDevice(row) {
  deleteDevice(row.id, row.name)  // FIXED: removed duplicate confirmation dialog - deleteDevice already shows confirmation
}

async function deleteDevice(id, name) {
  dialog.warning({
    title: t('devices.confirmDeleteDevice'),
    content: t('devices.confirmDeleteDeviceDesc', { id, name: name || id }),  // FIXED: 此前漏传 name，弹窗显示字面 "name"
    positiveText: t('common.delete'),
    negativeText: t('common.cancel'),
    onPositiveClick: async () => {
      deletingIds.value.add(id)
      try { await api.deleteDevice(id); message.success(t('devices.deviceDeleted')); await loadData() }
      catch (e) { message.error(t('devices.deleteFailed') + ': ' + (e.response?.data?.detail || e.message)) }
      finally { deletingIds.value.delete(id) }
    }
  })
}

// FIXED: 格式化点位展示地址 —— modbus 纯数字地址按后端 auto 规则给出 5 位规范地址
//（bool→线圈区 00001 起，其他→保持寄存器区 40001 起），带前缀/非 modbus 原样展示
function formatPointAddress(addr, dataType, protocol) {
  if (addr === undefined || addr === null || addr === '') return '-'
  const raw = String(addr)
  if (!String(protocol || '').startsWith('modbus')) return raw
  if (/^\d+$/.test(raw)) {
    const n = parseInt(raw, 10)
    const base = String(dataType || '').toLowerCase() === 'bool' ? 1 : 40001
    return `${raw} (${base + n})`
  }
  return raw
}

function buildPointAddressMap(config) {
  const map = {}
  const pts = Array.isArray(config?.points) ? config.points : []
  pts.forEach((p) => {
    map[p.name] = formatPointAddress(p.address, p.data_type, config?.protocol)
  })
  return map
}

async function viewPoints(id) {
  try {
    const [res, deviceInfo, configRes] = await Promise.all([
      api.getDevicePoints(id),
      api.getDevice(id).catch(() => null),
      api.getDeviceConfig(id).catch(() => null),
    ])
    currentPoints.value = Array.isArray(res?.points) ? res.points : (Array.isArray(res) ? res : [])
    currentViewDeviceId.value = id
    currentViewDeviceInfo.value = deviceInfo
    currentViewProtocol.value = configRes?.protocol || deviceInfo?.protocol || ''
    pointAddressMap.value = buildPointAddressMap(configRes)
    writePointName.value = ''
    writePointValue.value = ''
    // Force 状态与快照可用性（UX）
    api.listForcedPoints(id).then(fp => { forcedPoints.value = fp }).catch(() => {})
    hasSnapshot.value = !!localStorage.getItem(_snapshotKey(id))
    // FIXED(UX): GB28181 测点里的 online 是模拟数据，与真实 SIP 注册状态无关——
    // 打开测点弹窗时顺带取链路状态展示，避免"没注册却显示 online=true"的误解
    gbLinkStatus.value = null
    if (currentViewProtocol.value === 'gb28181') {
      api.getDeviceConnectionGuide(id).then(g => { if (currentViewDeviceId.value === id) gbLinkStatus.value = g?.link_status || null }).catch(() => {})
    }
    showPointsModal.value = true
  } catch (e) { message.error(t('devices.readPointsFailed') + ': ' + (e.response?.data?.detail || e.message)) }
}

async function refreshCurrentPoints() {
  if (!currentViewDeviceId.value || pointsPollingInFlight) return

  pointsPollingInFlight = true
  try {
    const res = await api.getDevicePoints(currentViewDeviceId.value)
    currentPoints.value = Array.isArray(res?.points) ? res.points : (Array.isArray(res) ? res : [])
  } catch (e) {
    // 轮询失败时保留上一次数据显示，避免弹窗每秒弹出错误提示。
    console.debug('Failed to refresh device points:', e.message)
  } finally {
    pointsPollingInFlight = false
  }
}

function stopPointsPolling() {
  if (pointsPollingTimer !== null) {
    window.clearInterval(pointsPollingTimer)
    pointsPollingTimer = null
  }
}

function startPointsPolling() {
  stopPointsPolling()
  pointsPollingTimer = window.setInterval(refreshCurrentPoints, 1000)
}

watch(showPointsModal, (visible) => {
  if (visible) {
    startPointsPolling()
  } else {
    stopPointsPolling()
  }
})

async function writeDevicePointQuick() {
  if (!currentViewDeviceId.value || !writePointName.value) {
    message.warning(t('devices.pleaseSelectPoint'))
    return
  }
  writeLoading.value = true
  try {
    // FIX: 根据点位 data_type 正确转换写入值，避免 bool("false")=true 的 Python 陷阱
    const selectedPoint = currentPoints.value.find(p => p.name === writePointName.value)
    const dt = selectedPoint?.data_type || selectedPoint?.dataType || ''
    let value
    const raw = String(writePointValue.value).trim()
    if (dt === 'bool') {
      value = ['true', '1', 'on', 'yes'].includes(raw.toLowerCase())
    } else if (['int16', 'int32', 'uint16', 'uint32'].includes(dt)) {
      value = parseInt(raw, 10)
      if (isNaN(value)) { message.warning(t('devices.invalidValue')); return }
    } else if (['float32', 'float64'].includes(dt)) {
      value = parseFloat(raw)
      if (isNaN(value)) { message.warning(t('devices.invalidValue')); return }
    } else {
      const numVal = Number(raw)
      value = isNaN(numVal) ? raw : numVal
    }
    await api.writeDevicePoint(currentViewDeviceId.value, writePointName.value, value)
    message.success(t('devices.pointWriteSuccess', { name: writePointName.value }))
    const res = await api.getDevicePoints(currentViewDeviceId.value)
    currentPoints.value = Array.isArray(res?.points) ? res.points : (Array.isArray(res) ? res : [])
  } catch (e) {
    message.error(t('devices.writeFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally { writeLoading.value = false }
}

async function resetDevicePointQuick() {
  if (!currentViewDeviceId.value || !writePointName.value) {
    message.warning(t('devices.pleaseSelectPoint'))
    return
  }
  resetLoading.value = true
  try {
    await api.resetDevicePoint(currentViewDeviceId.value, writePointName.value)
    message.success(t('devices.pointResetSuccess', { name: writePointName.value }))
    const res = await api.getDevicePoints(currentViewDeviceId.value)
    currentPoints.value = Array.isArray(res?.points) ? res.points : (Array.isArray(res) ? res : [])
  } catch (e) {
    message.error(t('devices.resetFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally { resetLoading.value = false }
}

async function resetAllPointsQuick() {
  if (!currentViewDeviceId.value) return
  resetLoading.value = true
  try {
    await api.resetAllDevicePoints(currentViewDeviceId.value)
    message.success(t('devices.allPointsResetSuccess'))
    const res = await api.getDevicePoints(currentViewDeviceId.value)
    currentPoints.value = Array.isArray(res?.points) ? res.points : (Array.isArray(res) ? res : [])
  } catch (e) {
    message.error(t('devices.resetFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally { resetLoading.value = false }
}

function openBatchCreateModal() {
  batchForm.value = { templateId: null, count: 5, namePrefix: '', idPrefix: '' }
  showBatchCreateModal.value = true
}

async function doBatchCreate() {
  try {
    await batchFormRef.value?.validate()
  } catch { return }
  batchCreating.value = true
  try {
    const tmpl = templates.value.find(t => t.id === batchForm.value.templateId)
    const configs = []
    for (let i = 1; i <= batchForm.value.count; i++) {
      configs.push({
        id: `${batchForm.value.idPrefix}-${String(i).padStart(3, '0')}`,
        name: `${batchForm.value.namePrefix}-${i}`,
        protocol: tmpl?.protocol || defaultProtocol,
        points: tmpl?.points || [{ ...defaultPointConfig }],
      })
    }
    const res = await api.batchCreateDevices(configs)
    showBatchCreateModal.value = false
    message.success(t('devices.batchCreatedSuccess', { count: res.created || configs.length }))
    await loadData()
  } catch (e) {
    message.error(t('devices.batchCreateFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally { batchCreating.value = false }
}

async function showGuide(id) {
  try {
    guideData.value = await api.getDeviceConnectionGuide(id)
    guideLang.value = 'python'
    showGuideModal.value = true
  } catch (e) { message.error(t('devices.getGuideFailed') + ': ' + (e.response?.data?.detail || e.message)) }
}

async function copyGuide() {
  const code = guideData.value?.code_examples?.[guideLang.value] || guideData.value?.code_example
  if (!code) return
  try {
    await navigator.clipboard.writeText(code)
    message.success(t('devices.codeCopied'))
  } catch (e) {
    message.error(t('devices.copyFailed'))
  }
}

async function openPipelineVerify(deviceId) {
  pipelineDeviceId.value = deviceId
  pipelineResult.value = null
  showPipelineModal.value = true
  await runPipelineVerify()
}

async function runPipelineVerify() {
  pipelineLoading.value = true
  pipelineResult.value = null
  try {
    pipelineResult.value = await api.verifyEdgelitePipeline(pipelineDeviceId.value)
  } catch (e) {
    pipelineResult.value = {
      ok: false,
      steps: { auth: { ok: false, error: e.response?.data?.detail || e.message } }
    }
  } finally { pipelineLoading.value = false }
}

function rerunPipelineVerify() { runPipelineVerify() }

async function pushFromPipeline() {
  pipelinePushLoading.value = true
  try {
    const res = await api.pushToEdgelite(pipelineDeviceId.value)
    if (res.skipped) {
      const reason = res.reason || ''
      if (res.error_type === 'unsupported' || reason.includes('not supported') || reason.includes('NOT_SUPPORTED')) {
        message.warning(t('devices.protocolNotSupportedByEdgeLite'))
      } else if (res.error_type === 'not_configured') {
        message.warning(t('devices.edgeliteNotConfiguredInSettings'))
      } else {
        message.warning(t('devices.deviceNotConfiguredEdgeLite'))
      }
    } else if (res.ok) {
      message.success(res.action === 'created' ? t('devices.deviceRegisteredToEdgeLite') : t('devices.deviceConfigUpdated'))
      await runPipelineVerify()
    } else {
      const errMsg = res.suggestion || res.error || t('common.unknownError')
      message.error(t('devices.pushFailed') + ': ' + errMsg)
    }
  } catch (e) {
    message.error(t('devices.pushFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally { pipelinePushLoading.value = false }
}

function getPipelineStepStatus(idx) {
  if (!pipelineResult.value || !pipelineResult.value.steps) return 'pending'
  const key = pipelineSteps.value[idx].key
  if (key === 'verify') {
    const collectOk = pipelineResult.value.steps.collect?.ok
    const hasComparison = pipelineResult.value.data_comparison?.length > 0
    if (collectOk && hasComparison) return 'success'
    return 'pending'
  }
  const step = pipelineResult.value.steps[key]
  if (!step) return 'pending'
  return step.ok ? 'success' : 'error'
}

function getPipelineStepDesc(idx) {
  if (!pipelineResult.value || !pipelineResult.value.steps) return ''
  const key = pipelineSteps.value[idx].key
  if (key === 'verify') {
    const comp = pipelineResult.value.data_comparison
    if (comp && comp.length > 0) {
      const matched = comp.filter(c => c.match).length
      return t('devices.pointMatchCount', { matched, total: comp.length })
    }
    return t('devices.waitingForData')
  }
  const step = pipelineResult.value.steps[key]
  if (!step) return t('devices.notExecuted')
  if (step.ok) {
    if (key === 'auth') return t('devices.authSuccess')
    if (key === 'register') return t('devices.registeredStatus', { status: step.status || 'ok' })
    if (key === 'connect') return t('devices.connectedStatus', { status: step.status || 'ok' })
    if (key === 'collect') return step.has_real_data ? t('devices.dataCollected') : t('devices.noRealData')
    return t('common.success')
  }
  return step.error || t('common.failed')
}

async function batchVerifyPipeline() {
  pipelineLoading.value = true
  let ok = 0, fail = 0, skip = 0
  try {
    // 优化：并发执行替代串行循环，提升速度；去掉逐个失败消息，统一汇总
    const results = await Promise.allSettled(selectedIds.value.map(id => api.verifyEdgelitePipeline(id)))
    results.forEach((r) => {
      if (r.status === 'rejected') { fail++; return }
      const res = r.value
      if (res.skipped) { skip++ }
      else if (res.ok) { ok++ }
      else { fail++ }
    })
  } finally {
    pipelineLoading.value = false
  }
  selectedIds.value = []
  const parts = []
  if (ok) parts.push(t('devices.pipelineOkCount', { count: ok }))
  if (skip) parts.push(t('devices.edgeliteNotConfiguredCount', { count: skip }))
  if (fail) parts.push(t('devices.pipelineFailCount', { count: fail }))
  const msg = parts.join(t('common.separator')) || t('devices.noOperation')
  if (fail > 0 && ok === 0) message.error(msg)
  else if (fail > 0) message.warning(msg)
  else message.success(msg)
}

// 设备详情
const resolvedAddresses = ref([])
const resolvedAddressColumns = computed(() => [
  { title: t('devices.pointName'), key: 'name', width: 160, ellipsis: { tooltip: true } },
  { title: t('devices.clientAddress'), key: 'display', render: (row) => h(NText, { code: true }, { default: () => row.display }) },
])
async function loadResolvedAddresses(id) {
  resolvedAddresses.value = []
  try {
    const res = await api.getResolvedAddresses(id)
    resolvedAddresses.value = (res.points || []).map(p => ({ name: p.name, display: p.display || p.address || p.node_id || '' }))
  } catch { /* 地址解析失败不打扰用户，卡片显示为空 */ }
}
async function copyResolvedAddresses() {
  if (resolvedAddresses.value.length === 0) return
  const text = resolvedAddresses.value.map(r => `${r.name}\t${r.display}`).join('\n')
  try {
    await navigator.clipboard.writeText(text)
    message.success(t('devices.copiedAddresses'))
  } catch {
    message.error(t('devices.copyAddressesFailed'))
  }
}
async function openDeviceDetail(id) {
  detailDeviceId.value = id
  showDetailModal.value = true
  detailData.value = null
  detailLoading.value = true
  loadResolvedAddresses(id)
  stateEventValue.value = ''
  stateReasonValue.value = ''
  try {
    detailData.value = await api.getDeviceDetail(id)
  } catch (e) {
    message.error(t('devices.loadDetailFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally { detailLoading.value = false }
}

async function doConfigureNetwork() {
  networkConfigLoading.value = true
  try {
    await api.configureNetwork(networkForm.value.profile, networkForm.value.enabled)
    message.success(t('devices.networkConfigured'))
    showNetworkModal.value = false
    if (detailDeviceId.value) await refreshDetail()
  } catch (e) {
    message.error(t('devices.networkConfigFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally { networkConfigLoading.value = false }
}

async function refreshDetail() {
  if (!detailDeviceId.value) return
  try {
    detailData.value = await api.getDeviceDetail(detailDeviceId.value)
  } catch { /* silent refresh */ }
}

async function doStateTransition() {
  if (!stateEventValue.value) {
    message.warning(t('devices.stateEvent'))
    return
  }
  stateTransitionLoading.value = true
  try {
    const res = await api.triggerStateTransition(detailDeviceId.value, stateEventValue.value, stateReasonValue.value)
    message.success(t('devices.stateTransitionSuccess', { from: res.from_state, to: res.to_state }))
    stateEventValue.value = ''
    stateReasonValue.value = ''
    await refreshDetail()
  } catch (e) {
    message.error(t('devices.stateTransitionFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally { stateTransitionLoading.value = false }
}

async function doInjectFault() {
  faultInjectLoading.value = true
  try {
    await api.injectDeviceFault(detailDeviceId.value, { ...faultForm.value })
    message.success(t('devices.faultInjected'))
    await refreshDetail()
  } catch (e) {
    message.error(t('devices.faultInjectFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally { faultInjectLoading.value = false }
}

async function doRemoveFault(faultId) {
  try {
    await api.removeDeviceFault(detailDeviceId.value, faultId)
    message.success(t('devices.faultRemoved'))
    await refreshDetail()
  } catch (e) {
    message.error(t('devices.faultRemoveFailed') + ': ' + (e.response?.data?.detail || e.message))
  }
}

async function doClearFaults() {
  try {
    const res = await api.clearDeviceFaults(detailDeviceId.value)
    message.success(t('devices.faultCleared', { count: res.cleared || 0 }))
    await refreshDetail()
  } catch (e) {
    message.error(t('devices.faultClearFailed') + ': ' + (e.response?.data?.detail || e.message))
  }
}

async function doAddControlLoop() {
  if (!loopForm.value.loop_id) {
    message.warning(t('devices.loopId'))
    return
  }
  loopAddLoading.value = true
  try {
    await api.addControlLoop(detailDeviceId.value, { ...loopForm.value })
    message.success(t('devices.loopAdded'))
    loopForm.value = { loop_id: '', loop_type: 'simple', setpoint_point: '', measurement_point: '', output_point: '' }
    await refreshDetail()
  } catch (e) {
    message.error(t('devices.loopAddFailed') + ': ' + (e.response?.data?.detail || e.message))
  } finally { loopAddLoading.value = false }
}

async function doRemoveControlLoop(loopId) {
  try {
    await api.removeControlLoop(detailDeviceId.value, loopId)
    message.success(t('devices.loopRemoved'))
    await refreshDetail()
  } catch (e) {
    message.error(t('devices.loopRemoveFailed') + ': ' + (e.response?.data?.detail || e.message))
  }
}

onMounted(loadData)
onBeforeUnmount(stopPointsPolling)
</script>
