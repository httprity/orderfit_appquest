import type { components as MobileContract } from '../api/mobile-generated-api';

type MobileSchema = MobileContract['schemas'];
export type MobileSession = MobileSchema['MobileSession'];
export type MobileSessionView = MobileSchema['SessionView'];
