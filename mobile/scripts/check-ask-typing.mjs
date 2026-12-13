import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { runInNewContext } from 'node:vm';
import ts from 'typescript';

const effects = [];
const state = { pending: false, reduced: false, starts: 0, stops: 0, values: [] };
const react = {
  useState: (initial) => [typeof initial === 'function' ? initial() : initial, () => {}],
  useRef: (initial) => ({ current: initial }),
  useEffect: (effect) => effects.push(effect),
};
const element = (type, props) => ({ type, props: props ?? {} });
const jsx = { jsx: element, jsxs: element, Fragment: 'Fragment' };
const Animated = {
  Value: class {
    constructor(value) { this.value = value; this.interpolations = []; state.values.push(this); }
    setValue(value) { this.value = value; }
    interpolate(config) { this.interpolations.push(config); return config; }
  },
  View: 'Animated.View',
  timing: (_value, config) => {
    assert.equal(config.isInteraction, false);
    assert.equal(config.useNativeDriver, native.Platform.OS !== 'web');
    return config;
  },
  loop: () => ({ start: () => { state.starts += 1; }, stop: () => { state.stops += 1; } }),
};
const native = { Animated, Easing: { linear: 'linear' }, Platform: { OS: 'web' }, View: 'View', Text: 'Text', TextInput: 'TextInput', Pressable: 'Pressable',
  ActivityIndicator: 'ActivityIndicator', KeyboardAvoidingView: 'KeyboardAvoidingView', ScrollView: 'ScrollView' };
const ui = Object.fromEntries(['Banner', 'Button', 'Card', 'Field', 'Heading', 'Pill', 'Screen', 'StickyBar', 'SummaryRow', 'T'].map((name) => [name, name]));
const common = {
  react,
  'react/jsx-runtime': jsx,
  'react-native': native,
  '@/components/ui': ui,
  '@/constants/theme': { fonts: {} },
  '@/lib/i18n': { usePrefs: () => ({ lang: 'en', colors: {}, t: (key) => key }) },
  '@/lib/use-reduced-motion': { useReducedMotion: () => state.reduced },
};

async function load(path, dependencies = {}) {
  const source = await readFile(new URL(path, import.meta.url), 'utf8');
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
  });
  const exports = {};
  const modules = { ...common, ...dependencies };
  runInNewContext(outputText, {
    exports,
    require(name) {
      assert.ok(name in modules, `Unexpected dependency: ${name}`);
      return modules[name];
    },
  });
  return exports;
}

const chat = await load('../src/components/AskChat.tsx', { '@/components/Icon': { Icon: 'Icon' } });
const indicator = chat.AskTypingIndicator();
assert.equal(indicator.props.accessibilityLabel, 'OrderFit is thinking');
assert.equal(indicator.props.accessibilityLiveRegion, 'polite');
assert.equal(state.values[0].interpolations.length, 3);
assert.equal(new Set(state.values[0].interpolations.map((item) => item.outputRange.join(','))).size, 3);
const stop = effects.pop()();
assert.equal(state.starts, 1);
stop();
assert.equal(state.stops, 1);
native.Platform.OS = 'ios';
chat.AskTypingIndicator();
effects.pop()()();
assert.equal(state.starts, 2);
assert.equal(state.stops, 2);
state.reduced = true;
chat.AskTypingIndicator();
assert.equal(effects.pop()(), undefined);
assert.equal(state.starts, 2);

const mutation = { useMutation: () => ({ isPending: state.pending, mutate() {} }) };
const confirmed = await load('../src/components/ConfirmedOrderAsk.tsx', {
  '@tanstack/react-query': mutation,
  '@/components/AskChat': chat,
  '@/lib/api/ask': {},
});
const kit = Object.fromEntries(['Body', 'ChipButton', 'DIcon', 'DScreen', 'Meta', 'PageTitle'].map((name) => [name, name]));
const decision = await load('../src/components/decision/AskOrderFitScreen.tsx', {
  '@tanstack/react-query': mutation,
  'react-native-safe-area-context': { useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }) },
  '@/components/ConsultButton': { useConsultAction: () => undefined },
  '@/lib/api/ask': {},
  '@/lib/api/hooks': { previewMockPaymentPlan() {} },
  '@/lib/decision-text': { useTx: () => (text) => text },
  '@/lib/format': { asciiDigits: (value) => value, formatDay: () => '', formatMoney: () => '' },
  '@/lib/order-decision': { chatScope: () => 'scope' },
  './DecisionState': { useDecisionState: () => ({ chats: {}, setChats() {} }) },
  './kit': { ...kit, useD: () => new Proxy({}, { get: () => ({}) }), usePad: () => 16, useLocalDigits: () => (text) => text },
});

// The redesigned chat has its own indicator; it follows the same animation, cleanup and reduced-motion rules.
state.reduced = false;
native.Platform.OS = 'web';
const typing = decision.Typing();
assert.equal(typing.props.accessibilityLiveRegion, 'polite');
assert.equal(typing.props.accessibilityLabel, 'OrderFit is answering');
const stopTyping = effects.pop()();
assert.equal(state.starts, 3);
stopTyping();
assert.equal(state.stops, 3);
state.reduced = true;
decision.Typing();
assert.equal(effects.pop()(), undefined);
assert.equal(state.starts, 3);

function contains(node, type) {
  if (!node || typeof node !== 'object') return false;
  if (Array.isArray(node)) return node.some((child) => contains(child, type));
  return node.type === type || contains(node.props?.children, type);
}
const review = { order_id: 'order', order: { order_value_minor: '1', currency: 'BDT' } };
for (const pending of [true, false]) {
  state.pending = pending;
  assert.equal(contains(confirmed.ConfirmedOrderAsk({ businessId: 'business', review, onRefresh() {}, initiallyOpen: true }), chat.AskTypingIndicator), pending);
  assert.equal(contains(decision.AskOrderFitScreen({ business: 'business', review, customer: 'Customer', verdict: 'adjust' }), decision.Typing), pending);
}
console.log('Typing indicator animation, reduced motion, cleanup and pending-state checks passed.');
