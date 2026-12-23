// 内置示例场景（社区需求：水厂加药泵/流量计比例联动）——"导入示例场景"一键使用。
// 与 examples/scenarios/*.json 保持同构；导入后可在场景编辑器画布中查看与调整。

export const scenarioExamples = [
  {
    key: 'dosing',
    label: '水厂加药联动（泵频率×冲程 → 流量计比例投加）',
    config: {
      id: 'demo-dosing',
      name: '示例 — 水厂智能加药',
      description: '原水流量计正弦波动，加药泵频率按 流量×投加系数 比例联动（expression），流量过低停泵、药剂罐低液位报警、药剂累计消耗。导入后在编辑器把表达式里的 3.6 改成你的投加系数。',
      devices: [
        {
          id: 'raw-water-meter', name: '原水流量计', protocol: 'modbus_tcp',
          points: [
            { name: 'raw_flow', address: '40010', data_type: 'float32', unit: 'm³/h', access: 'r', generator_type: 'sine', description: '原水瞬时流量', min_value: 200, max_value: 800, generator_config: { min: 200, max: 800, period: 300 } },
          ],
          protocol_config: { slave_id: 5 },
        },
        {
          id: 'dosing-pump', name: '加药泵', protocol: 'modbus_tcp',
          points: [
            { name: 'pump_run', address: '00030', data_type: 'bool', access: 'rw', generator_type: 'fixed', fixed_value: false },
            { name: 'dosing_freq', address: '40040', data_type: 'float32', unit: 'Hz', access: 'rw', generator_type: 'fixed', fixed_value: 0 },
            { name: 'chem_level', address: '40042', data_type: 'float32', unit: 'm', access: 'r', generator_type: 'sine', min_value: 0.3, max_value: 1.2, generator_config: { min: 0.3, max: 1.2, period: 900 } },
            { name: 'chem_accum', address: '40044', data_type: 'float32', unit: 'kg', access: 'rw', generator_type: 'fixed', fixed_value: 0 },
            { name: 'low_level_alarm', address: '00031', data_type: 'bool', access: 'r', generator_type: 'fixed', fixed_value: false },
          ],
          protocol_config: { slave_id: 6 },
        },
      ],
      rules: [
        { id: 'r-dosing-proportional', name: '比例投加：泵频率 = 流量 × 0.06（表达式）', rule_type: 'collaboration', source_device_id: 'raw-water-meter', source_point: 'raw_flow', condition: { operator: '>=', value: 50 }, actions: [{ target_device_id: 'dosing-pump', target_point: 'dosing_freq', action_type: 'expression', value: 'value * 0.06' }], cooldown: 2 },
        { id: 'r-pump-on', name: '流量达标→启泵', rule_type: 'threshold', source_device_id: 'raw-water-meter', source_point: 'raw_flow', condition: { operator: '>=', value: 50 }, target_device_id: 'dosing-pump', target_point: 'pump_run', target_value: 1 },
        { id: 'r-pump-off', name: '流量过低→停泵并归零频率', rule_type: 'collaboration', source_device_id: 'raw-water-meter', source_point: 'raw_flow', condition: { operator: '<', value: 50 }, actions: [{ target_device_id: 'dosing-pump', target_point: 'pump_run', action_type: 'set', value: 0 }, { target_device_id: 'dosing-pump', target_point: 'dosing_freq', action_type: 'set', value: 0 }] },
        { id: 'r-chem-alarm', name: '药剂罐低液位→报警', rule_type: 'threshold', source_device_id: 'dosing-pump', source_point: 'chem_level', condition: { operator: '<', value: 0.5 }, target_device_id: 'dosing-pump', target_point: 'low_level_alarm', target_value: 1 },
        { id: 'r-chem-consume', name: '药剂累计投加量：每60秒+1.2kg', rule_type: 'timer', source_device_id: 'dosing-pump', source_point: 'chem_accum', condition: { interval: 60, action: 'increment', step: 1.2 }, target_device_id: 'dosing-pump', target_point: 'chem_accum', target_value: 1.2 },
      ],
    },
  },
]
