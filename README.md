# AIM 공구 마모 진단 서비스 · 배포 저장소

AIM은 CNC 가공 중에 모은 공구 사진과 센서 데이터를 AI로 분석해 **공구를 언제 바꿔야 하는지 알려주는 서비스**입니다.
이 저장소에는 그 서비스를 Kubernetes에 배포하고, 문제가 생기면 되돌리는 설정이 코드로 들어 있습니다.

**서비스** [aimw.duckdns.org](https://aimw.duckdns.org) (가입 후 관리자 승인 필요) · **애플리케이션 코드** [vanilla-3tier-arch-2](https://github.com/Goodee-AIM/vanilla-3tier-arch-2)

![공구 마모 모니터링 화면. 예측 마모량이 200µm를 넘어 위험으로 표시된 상태](docs/images/service-monitoring.png)
<sub>시연 환경에서 촬영한 모니터링 화면</sub>

## 이 저장소에서 볼 만한 것

| 무엇을 | 결과 | 코드 |
|---|---|---|
| **성능이 나쁜 AI 모델을 자동으로 되돌리기** | 장애 시험 11회 모두 이전 모델로 롤백. 첫 시험을 뺀 10회는 58~105초, 중앙값 80초 | [`auto_rollback.py`](scripts/auto_rollback.py) |
| **Git에 남는 배포** | 2026-12-03~12-25 동안 Jenkins가 커밋한 서비스 배포 161건 | [`k8s/`](k8s) · [`Jenkinsfile.model-deploy`](Jenkinsfile.model-deploy) |
| **서버 한 대가 멈춰도 이어지는 서비스** | 화면·API·AI 추론·로그인을 서로 다른 노드에 2개씩 배치 | [`serving-k8s.yaml`](k8s/serving-k8s.yaml) |
| **승인받은 사람만 쓰는 로그인** | 관리자가 승인해야 이용 가능, 운영 도구는 VPN 안에서만 접속 | [`auth/`](auth) |

롤백 시간은 이 저장소의 Git 기록에서 `Model FAULT_TEST` 커밋과 바로 다음 `Model ROLLBACK` 커밋의 간격을 잰 값입니다. 롤백 커밋 뒤 새 Pod가 뜨는 시간은 들어 있지 않고, 첫 시험은 702초가 걸렸습니다.

## 기술 스택

| 분야 | 기술 |
|---|---|
| **배포 자동화** | ![Gitea](https://img.shields.io/badge/Gitea-2B3648?style=flat-square&logo=gitea&logoColor=86C440) ![Jenkins](https://img.shields.io/badge/Jenkins-2B3648?style=flat-square&logo=jenkins&logoColor=F0706A) ![SonarQube](https://img.shields.io/badge/SonarQube-2B3648?style=flat-square&logo=sonarqubeserver&logoColor=5AA9F5) ![Buildah](https://img.shields.io/badge/Buildah-2B3648?style=flat-square) ![Zot](https://img.shields.io/badge/Zot-2B3648?style=flat-square) ![Argo CD](https://img.shields.io/badge/Argo_CD-2B3648?style=flat-square&logo=argo&logoColor=FF9466) |
| **인프라** | ![NHN Cloud](https://img.shields.io/badge/NHN_Cloud-2B3648?style=flat-square) ![Kubernetes](https://img.shields.io/badge/Kubernetes-2B3648?style=flat-square&logo=kubernetes&logoColor=6B9BFF) ![CRI-O](https://img.shields.io/badge/CRI--O-2B3648?style=flat-square) ![Podman](https://img.shields.io/badge/Podman-2B3648?style=flat-square&logo=podman&logoColor=C77DDB) |
| **모니터링** | ![Prometheus](https://img.shields.io/badge/Prometheus-2B3648?style=flat-square&logo=prometheus&logoColor=FF7A4D) ![Grafana](https://img.shields.io/badge/Grafana-2B3648?style=flat-square&logo=grafana&logoColor=FF9640) ![Alertmanager](https://img.shields.io/badge/Alertmanager-2B3648?style=flat-square) |
| **네트워크 · 인증** | ![Envoy Gateway](https://img.shields.io/badge/Envoy_Gateway-2B3648?style=flat-square&logo=envoyproxy&logoColor=D48AC2) ![Cilium](https://img.shields.io/badge/Cilium-2B3648?style=flat-square&logo=cilium&logoColor=F8C517) ![WireGuard](https://img.shields.io/badge/WireGuard-2B3648?style=flat-square&logo=wireguard&logoColor=F0666A) ![BIND](https://img.shields.io/badge/BIND-2B3648?style=flat-square) ![Nginx](https://img.shields.io/badge/Nginx-2B3648?style=flat-square&logo=nginx&logoColor=22C55E) ![Keycloak](https://img.shields.io/badge/Keycloak-2B3648?style=flat-square&logo=keycloak&logoColor=E5E7EB) |
| **모델 운영** | ![MLflow](https://img.shields.io/badge/MLflow-2B3648?style=flat-square&logo=mlflow&logoColor=38BDF8) ![ONNX Runtime](https://img.shields.io/badge/ONNX_Runtime-2B3648?style=flat-square&logo=onnx&logoColor=60A5FA) |
| **데이터 저장** | ![MySQL](https://img.shields.io/badge/MySQL-2B3648?style=flat-square&logo=mysql&logoColor=6FB1DC) ![MinIO](https://img.shields.io/badge/MinIO-2B3648?style=flat-square&logo=minio&logoColor=F0637C) |

## 배포는 이렇게 흘러갑니다

```mermaid
flowchart LR
    code["코드 Push"] --> jenkins["Jenkins<br/>테스트 · 이미지 빌드"]
    jenkins <--> sonar["SonarQube<br/>Quality Gate"]
    jenkins --> zot[("Zot<br/>이미지 저장소")]
    jenkins -- "이미지 태그 커밋" --> repo["<b>aim-deploy</b><br/>이 저장소"]

    mlflow["MLflow<br/>운영 모델 지정"] --> watch["Model Watch<br/>변경 감시"]
    watch --> mdeploy["Model Deploy<br/>검사"]
    mdeploy -- "모델 버전 커밋" --> repo

    repo --> argo["Argo CD<br/>동기화"]
    argo --> k8s["Kubernetes"]
    zot -. "이미지 내려받기" .-> k8s

    style repo fill:#dbeafe,stroke:#2563eb,color:#0f172a
```

앱이든 AI 모델이든 **이 저장소에 커밋이 생기면 Argo CD가 클러스터에 반영**합니다. 되돌릴 때도 커밋으로 되돌립니다. 언제 무엇이 바뀌었는지는 커밋 목록에 그대로 남습니다.

## AI 모델이 나빠지면 스스로 되돌립니다

모델 서버가 정상 응답하더라도 예측이 틀리면 서비스는 고장 난 것과 같습니다. 그래서 서버 상태와 별도로 **예측 품질**을 계속 확인합니다.

1. 검증기가 정해 둔 데이터 12건으로 배포된 모델을 주기적으로 평가합니다.
2. 기준 모델과의 평균 차이가 50µm를 넘는 평가가 **2회 연속** 나오면 장애로 확정합니다.
3. 롤백 컨트롤러가 5초마다 이 지표를 읽고, 장애를 확인하면 Jenkins에 롤백을 요청합니다.
4. 이전 모델 버전이 커밋되고 Argo CD가 반영합니다. 다시 평가해 통과해야 복구로 봅니다.

![MLOps 관제 화면. 저성능 모델 배포 후 롤백과 V1 품질 통과가 기록된 모습](docs/images/model-rollback.png)

잘못된 롤백을 막는 조건도 두었습니다.

- 90초가 지난 평가 결과는 사용하지 않습니다.
- 장애 한 건에 롤백은 한 번만 요청합니다.
- 배포 파이프라인은 `k8s/serving-k8s.yaml` 말고 다른 파일이 바뀌면 멈춥니다.
- 배포 옵션을 켜지 않으면 바뀔 내용만 보여 주고 끝납니다.

<details>
<summary><b>장애 시험 11회 기록 보기</b></summary>

| 시험 시각 | 배포 → 롤백 커밋 |
|---|---:|
| 12-22 14:55 | 702초 |
| 12-22 15:49 | 73초 |
| 12-22 16:09 | 74초 |
| 12-22 16:20 | 58초 |
| 12-23 12:35 | 80초 |
| 12-23 16:26 | 82초 |
| 12-23 17:48 | 105초 |
| 12-24 09:38 | 90초 |
| 12-24 11:32 | 80초 |
| 12-24 12:02 | 80초 |
| 12-24 14:20 | 95초 |

직접 확인하려면 아래 명령을 실행합니다.

```bash
git log --reverse --date=iso --format="%ad  %s" --grep="Model FAULT_TEST" --grep="Model ROLLBACK"
```

</details>

## 서버 한 대가 멈춰도 서비스는 이어집니다

화면(frontend), API(backend), AI 추론(serving), 로그인(Keycloak)에 같은 원칙을 적용했습니다.

| 상황 | 설정 | 효과 |
|---|---|---|
| 노드 장애 | 2개씩 실행하고 서로 다른 노드에 강제 배치 | 한 대가 멈춰도 다른 노드의 Pod가 요청을 처리 |
| 노드 응답 없음 | 축출 대기 시간을 기본 300초에서 10초로 단축 | 대체 Pod를 더 빨리 생성 |
| 새 버전 배포 | `maxUnavailable: 0`, `maxSurge: 1` | 새 Pod가 준비된 뒤 기존 Pod를 종료 |
| 느린 시작 | startup · readiness probe | 모델 로딩이 끝난 Pod에만 요청 전달 |

공정 데이터를 보내는 IoT 게이트웨이 VM이 멈추면 [복구 컨트롤러](k8s/iot-recovery-controller.yaml)가 알림을 받아 NHN Cloud API로 다시 켭니다.

## 로그인과 권한

```mermaid
flowchart LR
    join["회원가입"] --> pending["승인 대기<br/>aim-pending"]
    pending -- "관리자 승인" --> user["일반 사용자<br/>aim-user"]
    user -. "권한 부여" .-> admin["관리자<br/>aim-admin"]
    user --> svc["공구 모니터링 · 알림"]
    admin --> ops["회원 승인 · 작업 기록 · Grafana"]
```

- **한 번 로그인으로 서비스와 Grafana까지** 이용합니다(Keycloak OIDC). Grafana는 관리자 권한이 있어야 열립니다.
- 관리 콘솔과 Grafana는 VPN 안에서만 접속합니다.
- Gateway와 Keycloak 사이, API·로그인 서버와 DB 사이도 TLS로 암호화하고 인증서를 검증합니다.
- 비밀번호와 토큰은 저장소에 두지 않고 Kubernetes Secret으로 참조합니다.
- 파일을 올려 진단하는 요청에는 호출 횟수 제한을 걸어 추론 서버에 요청이 몰리지 않게 했습니다.

자세한 내용은 [`auth/README.md`](auth/README.md)에 정리했습니다.

## 전체 구성

![AIM 전체 구성도. 네트워크, Kubernetes 노드, IoT, CI/CD, MLOps](docs/images/architecture.png)

MySQL 이중화 클러스터, Prometheus와 품질 검증기, Argo CD 자체 설정은 이 저장소 밖에서 관리합니다.

```text
aim-deploy
├── kustomization.yaml        Argo CD가 읽는 시작점
├── k8s/                      화면 · API · AI 추론 · MLflow · DB · 복구 컨트롤러
├── auth/                     Keycloak 배포, 역할과 권한, 초기 설정 자동화
├── monitoring/               Grafana SSO 설정
├── config/                   Nginx 라우팅과 요청 제한
├── scripts/                  모델 변경 감시, 배포 정보 수정, 자동 롤백
├── sql/                      DB 스키마와 변경 이력
├── Jenkinsfile.model-watch   운영 모델이 바뀌었는지 감시
└── Jenkinsfile.model-deploy  모델 배포 · 장애 시험 · 롤백
```

## 직접 확인해 보기

클러스터 없이도 배포 결과물을 미리 볼 수 있습니다.

```bash
git clone https://github.com/Goodee-AIM/aim-deploy.git
cd aim-deploy

# 실제로 배포될 매니페스트 출력
kubectl kustomize .
kubectl kustomize auth

# 모델 버전을 바꾸면 무엇이 달라지는지 확인 (파일은 바뀌지 않음)
pip install "ruamel.yaml>=0.18,<1"
python scripts/update_model_manifest.py --version 2
```

## 남은 과제

- **MLflow 이중화**: 지금은 1개로 운영합니다. 실행 중인 추론에는 영향이 없지만, 멈춘 동안에는 새 추론 Pod가 모델을 받을 수 없습니다.
- **검증 데이터 확대**: 12건은 급격한 품질 저하를 잡는 용도입니다. 완만한 저하까지 보려면 데이터가 더 필요합니다.
- **매니페스트 사전 검사**: 설정 오류가 클러스터에 닿기 전에 걸러지도록, 커밋 단계의 Kustomize 빌드와 스키마 검사가 필요합니다.

## 팀

| 이름 | 담당 |
|---|---|
| 구민석 (팀장) | Kubernetes 구축, 배포 자동화 |
| 강지인 | 인증 및 접근 제어, 모델 검증과 롤백 |
| 김정훈 | 인프라 모니터링, 배포 자동화 |
| 신상석 | 네트워크 보안, 서비스 도메인 관리 |
| 오성일 | 부하 분산 구축, 코드 품질 검증 |
