// W7 - Tải theo BẬC (số request/giây cố định cho mỗi bậc) để so sánh với metric Prometheus của catalogue.
// Dùng executor ramping-arrival-rate: k6 bắn đúng N request/giây bất kể độ trễ, nên "tải đưa vào" là
// con số đã biết, có thể đối chiếu với rate(http_requests_total[1m]) do Prometheus đo.
//
// Biến môi trường (đặt trong k6-w7-job.yaml):
//   BASE_URL  http://catalogue-service:8001   (gọi thẳng catalogue)
//   QUERY     "?limit=20"                      chuỗi query thêm vào /products
//   RATES     "10,20,40,60"                    các bậc request/giây, cách nhau dấu phẩy
//   HOLD      "2m"                             thời gian giữ mỗi bậc
//   RAMP      "10s"                            thời gian chuyển giữa hai bậc
//   COOLDOWN  "1m"                             thời gian nghỉ ở cuối (tải 0) để Prometheus ghi nhận hạ tải
//
// Mốc thời gian bắt đầu/kết thúc được in ra log: dùng nó để đổi sang khoảng thời gian truy vấn Prometheus.

import http from 'k6/http';
import { check } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://catalogue-service:8001';
const QUERY = __ENV.QUERY || '?limit=20';
const RATES = (__ENV.RATES || '10,20,40,60').split(',').map((s) => parseInt(s.trim(), 10));
const HOLD = __ENV.HOLD || '2m';
const RAMP = __ENV.RAMP || '10s';
const COOLDOWN = __ENV.COOLDOWN || '1m';

const stages = [];
RATES.forEach((rate) => {
  stages.push({ target: rate, duration: RAMP });   // chuyển sang bậc mới
  stages.push({ target: rate, duration: HOLD });   // giữ bậc
});
stages.push({ target: 0, duration: RAMP });
stages.push({ target: 0, duration: COOLDOWN });

export const options = {
  scenarios: {
    steps: {
      executor: 'ramping-arrival-rate',
      startRate: RATES[0],
      timeUnit: '1s',
      preAllocatedVUs: 50,
      maxVUs: 300,
      stages,
    },
  },
  // Không dùng abortOnFail: muốn chạy hết để có đủ số liệu, kể cả khi vượt ngưỡng.
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<1000'],
  },
};

export function setup() {
  console.log(`W7_START ${new Date().toISOString()} BASE_URL=${BASE_URL} QUERY=${QUERY} RATES=${RATES.join(',')} HOLD=${HOLD} RAMP=${RAMP}`);
}

export default function () {
  const res = http.get(`${BASE_URL}/products${QUERY}`);
  check(res, { 'status 200': (r) => r.status === 200 });
}

export function teardown() {
  console.log(`W7_END ${new Date().toISOString()}`);
}
