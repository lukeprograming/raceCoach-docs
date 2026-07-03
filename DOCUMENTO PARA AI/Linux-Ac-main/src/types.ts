export interface ArchSolution {
  id: string;
  name: string;
  description: string;
  pros: string[];
  cons: string[];
  stability: "Alta" | "Média" | "Baixa";
  performance: "Ultra Rápida" | "Excelente" | "Moderada" | "Instável";
  difficulty: "Fácil" | "Médio" | "Difícil" | "Extremo";
  proTip: string;
  wineLevel: "Nativo Linux" | "Dentro do Wine" | "Híbrido";
  schematic: string;
}

export interface TelemetryPoint {
  distance: number; // exact distance in meters (0 to trackLength)
  timeOffset: number; // time offset in seconds
  speed: number; // km/h
  rpm: number; // rpm
  throttle: number; // float 0 to 1
  brake: number; // float 0 to 1
  gear: number; // integer 1-6
}

export interface LapData {
  lapIndex: number;
  driverName: string;
  lapTimeStr: string;
  lapTimeSeconds: number;
  isValid: boolean;
  points: TelemetryPoint[];
}

export interface TrackConfig {
  id: string;
  name: string;
  lengthMeters: number;
  recordTimeStr: string;
}
