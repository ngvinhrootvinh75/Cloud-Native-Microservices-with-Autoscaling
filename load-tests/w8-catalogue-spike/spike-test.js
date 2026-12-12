// W8 - Spike Load cho catalogue-service: tải nền thấp, TĂNG ĐỘT BIẾN lên mức cao, giữ, rồi hạ về tải nền.
// Dùng ramping-arrival-rate: k6 bắn đúng N request/giây bất kể độ trễ. Nếu hệ thống không theo kịp, k6 báo
// `dropped_iterations` (request không kịp gửi) - đây cũng là một dạng lỗi, phải ghi trong báo cáo.
// Chạy CÙNG một kịch bản cho cả 3 chế độ (No HPA / CPU HPA / RPS HPA) để so sánh công bằng.
//
// Biến môi trường (đặt trong k6-w8-job.yaml):
//   BASE_URL     http://catalogue-service:8001   (gọi thẳng catalogue, tách khỏi nghẽn của api-service)
//   QUERY        "?limit=20"
//   BASE_RATE    20      request/giây ở tải nền
//   SPIKE_RATE   150     request/giây ở đỉnh spike
//   BASE_DUR     2m      thời gian tải nền trước spike
//   SPIKE_RAMP   5s      thời gian tăng từ tải nền lên đỉnh (càng ngắn càng "đột biến")
//   SPIKE_HOLD   5m      thời gian giữ đỉnh
//   RECOVERY     8m      thời gian ở tải nền SAU spike (để quan sát hạ tải; giữ tải nền để metric không biến mất)
//
// Mốc thời gian được in ra ở dòng W8_MARKERS (UTC). analyze_spike.py đọc dòng này.

import http from 'k6/http';
import { check } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://catalogue-service:8001';
const QUERY = __ENV.QUERY || '?limit=20';
const BASE_RATE = parseInt(__ENV.BASE_RATE || '20', 10);
const SPIKE_RATE = parseInt(__ENV.SPIKE_RATE || '150', 10);
const BASE_DUR = __ENV.BASE_DUR || '2m';
const SPIKE_RAMP = __ENV.SPIKE_RAMP || '5s';
const SPIKE_HOLD = __ENV.SPIKE_HOLD || '5m';
const RECOVERY = __ENV.RECOVERY || '8m';
const DOWN_RAMP = '5s';

function toSec(s) {
  const m = /^(\d+)(s|m|h)$/.exec(s);
  if (!m) throw new Error(`Thời lượng không hợp lệ: ${s} (dùng dạng 30s, 2m, 1h)`);
  return parseInt(m[1], 10) * { s: 1, m: 60, h: 3600 }[m[2]];
}

export const options = {
  scenarios: {
    spike: {
      executor: 'ramping-arrival-rate',
      startRate: BASE_RATE,
      timeUnit: '1s',
      preAllocatedVUs: 100,
      maxVUs: 500,
      stages: [
        { target: BASE_RATE, duration: BASE_DUR },
        { target: SPIKE_RATE, duration: SPIKE_RAMP },
        { target: SPIKE_RATE, duration: SPIKE_HOLD },
        { target: BASE_RATE, duration: DOWN_RAMP },
        { target: BASE_RATE, duration: RECOVERY },
      ],
    },
  },
  // Không abortOnFail: muốn có đủ số liệu kể cả khi vượt ngưỡng (đặc biệt ở chế độ No HPA).
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<1000'],
  },
};

export function setup() {
  const t0 = Date.now();
  const iso = (sec) => new Date(t0 + sec * 1000).toISOString();
  const spikeStart = toSec(BASE_DUR);
  const spikeFull = spikeStart + toSec(SPIKE_RAMP);
  const spikeEnd = spikeFull + toSec(SPIKE_HOLD);
  const end = spikeEnd + toSec(DOWN_RAMP) + toSec(RECOVERY);
  console.log(
    `W8_MARKERS start=${iso(0)} spike_start=${iso(spikeStart)} spike_full=${iso(spikeFull)} ` +
      `spike_end=${iso(spikeEnd)} end=${iso(end)} base_rate=${BASE_RATE} spike_rate=${SPIKE_RATE} ` +
      `base_url=${BASE_URL} query=${QUERY}`
  );
}

export default function () {
  const res = http.get(`${BASE_URL}/products${QUERY}`);
  check(res, { 'status 200': (r) => r.status === 200 });
}
