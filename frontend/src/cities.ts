export type RegionKey = 'North Fog Belt' | 'Major Metros' | 'West & Central' | 'East & Hills' | 'South';

export interface AirportCity {
  icao: string;
  iata: string;
  city: string;
  state: string;
  region: RegionKey;
  coords: [number, number]; // [lon, lat]
  defaultStation: string;
  fogProne?: boolean;
}

export interface RailStation {
  code: string;
  name: string;
  city: string;
  coords: [number, number];
}

export const AIRPORTS: AirportCity[] = [
  // North India Fog Belt
  { icao: 'VIDP', iata: 'DEL', city: 'Delhi', state: 'Delhi NCR', region: 'North Fog Belt', coords: [77.1025, 28.5562], defaultStation: 'NDLS', fogProne: true },
  { icao: 'VICG', iata: 'IXC', city: 'Chandigarh', state: 'Chandigarh', region: 'North Fog Belt', coords: [76.7885, 30.6735], defaultStation: 'CDG', fogProne: true },
  { icao: 'VIAR', iata: 'ATQ', city: 'Amritsar', state: 'Punjab', region: 'North Fog Belt', coords: [74.7973, 31.7094], defaultStation: 'ASR', fogProne: true },
  { icao: 'VILK', iata: 'LKO', city: 'Lucknow', state: 'Uttar Pradesh', region: 'North Fog Belt', coords: [80.8893, 26.7606], defaultStation: 'LKO', fogProne: true },
  { icao: 'VIJP', iata: 'JAI', city: 'Jaipur', state: 'Rajasthan', region: 'North Fog Belt', coords: [75.8122, 26.8242], defaultStation: 'JP', fogProne: true },
  { icao: 'VEBN', iata: 'VNS', city: 'Varanasi', state: 'Uttar Pradesh', region: 'North Fog Belt', coords: [82.8593, 25.4524], defaultStation: 'BSB', fogProne: true },
  { icao: 'VEPT', iata: 'PAT', city: 'Patna', state: 'Bihar', region: 'North Fog Belt', coords: [85.0880, 25.5913], defaultStation: 'PNBE', fogProne: true },
  { icao: 'VIKA', iata: 'KNU', city: 'Kanpur', state: 'Uttar Pradesh', region: 'North Fog Belt', coords: [80.4101, 26.4041], defaultStation: 'CNB', fogProne: true },
  { icao: 'VEAB', iata: 'IXD', city: 'Prayagraj', state: 'Uttar Pradesh', region: 'North Fog Belt', coords: [81.7340, 25.4401], defaultStation: 'PRYJ', fogProne: true },
  { icao: 'VIAG', iata: 'AGR', city: 'Agra', state: 'Uttar Pradesh', region: 'North Fog Belt', coords: [77.9609, 27.1576], defaultStation: 'AGC', fogProne: true },
  { icao: 'VIDN', iata: 'DED', city: 'Dehradun', state: 'Uttarakhand', region: 'North Fog Belt', coords: [78.1803, 30.1897], defaultStation: 'DDN', fogProne: true },

  // Major Metros
  { icao: 'VABB', iata: 'BOM', city: 'Mumbai', state: 'Maharashtra', region: 'Major Metros', coords: [72.8656, 19.0896], defaultStation: 'MMCT' },
  { icao: 'VOBL', iata: 'BLR', city: 'Bengaluru', state: 'Karnataka', region: 'Major Metros', coords: [77.7066, 13.1986], defaultStation: 'SBC' },
  { icao: 'VOHS', iata: 'HYD', city: 'Hyderabad', state: 'Telangana', region: 'Major Metros', coords: [78.4299, 17.2403], defaultStation: 'SC' },
  { icao: 'VECC', iata: 'CCU', city: 'Kolkata', state: 'West Bengal', region: 'Major Metros', coords: [88.4467, 22.6547], defaultStation: 'HWH', fogProne: true },
  { icao: 'VOMM', iata: 'MAA', city: 'Chennai', state: 'Tamil Nadu', region: 'Major Metros', coords: [80.1693, 12.9900], defaultStation: 'MAS' },
  { icao: 'VAPO', iata: 'PNQ', city: 'Pune', state: 'Maharashtra', region: 'Major Metros', coords: [73.9197, 18.5822], defaultStation: 'PUNE' },

  // West & Central
  { icao: 'VAAH', iata: 'AMD', city: 'Ahmedabad', state: 'Gujarat', region: 'West & Central', coords: [72.6347, 23.0772], defaultStation: 'ADI' },
  { icao: 'VOGO', iata: 'GOI', city: 'Goa', state: 'Goa', region: 'West & Central', coords: [73.8314, 15.3808], defaultStation: 'MAO' },
  { icao: 'VABP', iata: 'BHO', city: 'Bhopal', state: 'Madhya Pradesh', region: 'West & Central', coords: [77.3374, 23.2875], defaultStation: 'BPL', fogProne: true },
  { icao: 'VAID', iata: 'IDR', city: 'Indore', state: 'Madhya Pradesh', region: 'West & Central', coords: [75.8011, 22.7217], defaultStation: 'INDB' },
  { icao: 'VANP', iata: 'NAG', city: 'Nagpur', state: 'Maharashtra', region: 'West & Central', coords: [79.0472, 21.0922], defaultStation: 'NGP' },

  // East & Hills
  { icao: 'VISR', iata: 'SXR', city: 'Srinagar', state: 'Jammu & Kashmir', region: 'East & Hills', coords: [74.7742, 33.9871], defaultStation: 'JAT', fogProne: true },
  { icao: 'VIJU', iata: 'IXJ', city: 'Jammu', state: 'Jammu & Kashmir', region: 'East & Hills', coords: [74.8374, 32.6891], defaultStation: 'JAT', fogProne: true },
  { icao: 'VEGT', iata: 'GAU', city: 'Guwahati', state: 'Assam', region: 'East & Hills', coords: [91.5859, 26.1061], defaultStation: 'GHY', fogProne: true },
  { icao: 'VEBD', iata: 'IXB', city: 'Bagdogra', state: 'West Bengal', region: 'East & Hills', coords: [88.3286, 26.6812], defaultStation: 'NJP', fogProne: true },
  { icao: 'VEBS', iata: 'BBI', city: 'Bhubaneswar', state: 'Odisha', region: 'East & Hills', coords: [85.8178, 20.2444], defaultStation: 'BBS' },
  { icao: 'VERC', iata: 'IXR', city: 'Ranchi', state: 'Jharkhand', region: 'East & Hills', coords: [85.3217, 23.3143], defaultStation: 'RNC' },

  // South
  { icao: 'VOCI', iata: 'COK', city: 'Kochi', state: 'Kerala', region: 'South', coords: [76.4019, 10.1520], defaultStation: 'ERS' },
];

export const RAIL_STATIONS: RailStation[] = [
  { code: 'UMB', name: 'Ambala Cantt', city: 'Ambala', coords: [76.8276, 30.3398] },
  { code: 'CDG', name: 'Chandigarh Jn', city: 'Chandigarh', coords: [76.8220, 30.7016] },
  { code: 'NDLS', name: 'New Delhi', city: 'New Delhi', coords: [77.2191, 28.6429] },
  { code: 'ASR', name: 'Amritsar Jn', city: 'Amritsar', coords: [74.8674, 31.6331] },
  { code: 'LDH', name: 'Ludhiana Jn', city: 'Ludhiana', coords: [75.8477, 30.9125] },
  { code: 'JUC', name: 'Jalandhar City', city: 'Jalandhar', coords: [75.5936, 31.3315] },
  { code: 'LKO', name: 'Lucknow Charbagh', city: 'Lucknow', coords: [80.9191, 26.8318] },
  { code: 'CNB', name: 'Kanpur Central', city: 'Kanpur', coords: [80.3512, 26.4539] },
  { code: 'BSB', name: 'Varanasi Jn', city: 'Varanasi', coords: [82.9873, 25.3266] },
  { code: 'PRYJ', name: 'Prayagraj Jn', city: 'Prayagraj', coords: [81.8339, 25.4448] },
  { code: 'PNBE', name: 'Patna Jn', city: 'Patna', coords: [85.1376, 25.6033] },
  { code: 'JP', name: 'Jaipur Jn', city: 'Jaipur', coords: [75.7878, 26.9196] },
  { code: 'AGC', name: 'Agra Cantt', city: 'Agra', coords: [77.9904, 27.1578] },
  { code: 'DDN', name: 'Dehradun', city: 'Dehradun', coords: [78.0332, 30.3143] },
  { code: 'HW', name: 'Haridwar', city: 'Haridwar', coords: [78.1558, 29.9479] },
  { code: 'JAT', name: 'Jammu Tawi', city: 'Jammu', coords: [74.8801, 32.7068] },
  { code: 'BPL', name: 'Bhopal Jn', city: 'Bhopal', coords: [77.4133, 23.2683] },
  { code: 'HWH', name: 'Howrah Jn', city: 'Kolkata', coords: [88.3426, 22.5839] },
  { code: 'NJP', name: 'New Jalpaiguri', city: 'Siliguri', coords: [88.4437, 26.6838] },
  { code: 'GHY', name: 'Guwahati', city: 'Guwahati', coords: [91.7503, 26.1823] },
  { code: 'ADI', name: 'Ahmedabad Jn', city: 'Ahmedabad', coords: [72.6008, 23.0268] },
  { code: 'MMCT', name: 'Mumbai Central', city: 'Mumbai', coords: [72.8194, 18.9690] },
  { code: 'PUNE', name: 'Pune Jn', city: 'Pune', coords: [73.8744, 18.5289] },
  { code: 'SBC', name: 'KSR Bengaluru', city: 'Bengaluru', coords: [77.5712, 12.9781] },
  { code: 'SC', name: 'Secunderabad', city: 'Hyderabad', coords: [78.5015, 17.4344] },
];

export const AIRPORT_MAP: Record<string, AirportCity> = Object.fromEntries(
  AIRPORTS.map((a) => [a.icao, a])
);

export const STATION_MAP: Record<string, RailStation> = Object.fromEntries(
  RAIL_STATIONS.map((s) => [s.code, s])
);

export const REGIONS: RegionKey[] = [
  'North Fog Belt',
  'Major Metros',
  'West & Central',
  'East & Hills',
  'South',
];
export type TransportMode = 'FLIGHT' | 'TRAIN' | 'CAR' | 'TWO_WHEELER';
