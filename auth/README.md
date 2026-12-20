# AIM Keycloak Authentication

## 1\. 구성

* Keycloak: 26.8.2
* Namespace: security
* Database: MySQL (공용 인스턴스, 별도 DB 및 계정)
* Realm: aim
* Protocol: OpenID Connect
* Service: ClusterIP (8443)
* Reverse Proxy: Envoy 연동 예정

## 2\. Clients

|Client|유형|역할|
|-|-|-|
|aim-frontend|Public|사용자 로그인 및 회원가입, PKCE|
|aim-backend|Confidential|회원 승인 Admin API|
|aim-grafana|Confidential|Grafana SSO|

## 3\. 회원 승인 및 권한

|Group|Realm Role|
|-|-|
|pending-members|aim-pending|
|approved-users|aim-user|
|approved-admins|aim-admin|

신규 회원은 pending-members 그룹에 자동으로 등록된다.

관리자는 AIM 관리자 페이지에서 회원을 승인하고,
일반 사용자 또는 관리자 권한을 부여한다.

승인 서비스 계정은 그룹 기반 권한 부여만 수행하며,
직접적인 Realm Role 변경 권한은 갖지 않는다.

## 4\. Backend API

* GET /api/auth/me
* GET /api/admin/users/pending
* POST /api/admin/users/{user\_id}/approve

승인 요청 Body:

{"role": "aim-user"}

또는

{"role": "aim-admin"}

모든 인증 요청은 Access Token을 사용한다.

Authorization: Bearer ACCESS\_TOKEN

## 5\. 운영 환경 사전 준비

다음 리소스는 운영 환경에서 별도로 생성해야 한다.

ConfigMaps:

* keycloak-config
* keycloak-ca

Secrets:

* keycloak-runtime
* keycloak-bootstrap-admin
* keycloak-tls
* keycloak-db-trust

실제 비밀번호, Client Secret, TLS Private Key는
Git 저장소에 저장하지 않는다.

MySQL에는 Keycloak 전용 Database와 계정을 생성한다.
애플리케이션 Database 및 계정을 재사용하지 않는다.

## 6\. 운영 환경 배포 순서

1. Keycloak 도메인 및 Envoy 라우팅 확정
2. MySQL Database 및 전용 계정 생성
3. security Namespace 생성
4. ConfigMap 및 Secret 생성
5. Keycloak 배포 (kubectl apply -k auth)
6. Keycloak 정상 실행 및 Realm Import 확인
7. Bootstrap Job 실행
8. 최초 AIM 관리자 계정 생성 및 권한 부여
9. 영구 Keycloak 관리 계정 확인 후 임시 관리자 제거
10. Frontend 및 Backend 연동
11. Grafana SSO 연동
12. 운영 환경 통합 검증

기존 Realm이 존재할 경우 시작 시 Realm Import가 생략된다.
Realm 설정 변경은 별도의 마이그레이션 작업이 필요하다.

## 7\. 네트워크 보안

* Keycloak 사용자 로그인 기능: 외부 접근 허용
* Keycloak 관리 콘솔 및 Admin API: 외부 직접 접근 제한
* Grafana: VPN 내부 접근만 허용
* MySQL: 내부 통신
* Keycloak Management Port(9000): 외부 노출 금지
* Envoy와 Keycloak 구간 TLS 적용 및 인증서 검증
* 신뢰할 수 있는 Proxy에서만 Forwarded Header 허용

## 8\. 팀원 연동 사항

Frontend:

* Keycloak 로그인 및 회원가입 연동
* 승인 대기 페이지 구현
* 사용자 Role에 따른 페이지 이동
* 관리자 회원 승인 API 연동
* 로그아웃 및 Access Token 갱신 처리

Backend:

* 기존 서비스 API 인증 및 인가 적용
* 일반 사용자 및 관리자 AI 추론 허용
* 사용자별 업로드 데이터 및 추론 요청 분리
* JWT sub 기반 데이터 소유권 확인

Infrastructure:

* Keycloak DNS 및 Envoy 라우팅
* TLS 인증서 및 CA 관리
* MySQL 전용 Database 및 계정 준비
* Grafana VPN 접근 제한
* Argo CD 배포 연동

## 9\. 운영 환경 확정 필요 사항

* Keycloak Public Domain
* Application Namespace
* MySQL Service Address
* MySQL TLS CA
* Envoy TLS 및 Proxy 구성
* Argo CD Application 구성

## 10\. 개발 환경 검증 범위

* Realm Export / Import
* 회원가입 및 승인 대기
* 그룹 기반 사용자 및 관리자 권한 부여
* Backend JWT 검증
* 관리자 API 접근 제한
* 승인 완료 회원 권한 변경 제한
* 서비스 계정 직접 Role 부여 제한
* Bootstrap Job 자동화
* Grafana SSO 초기 검증

운영 환경 TLS 구성, 전체 서비스 통합,
최종 Realm 기반 Grafana 재검증은 추가로 수행한다.

다중 Backend Replica 환경에서는 동시 회원 승인에 대한
분산 동시성 제어를 추가 검토한다.

## 초기 구축 완료 후 Bootstrap 관리자 정리

keycloak-bootstrap-admin Secret은 Keycloak 최초 구축 및
Service Account 권한 초기화 과정에서만 사용한다.

1. 개인 관리자 계정을 생성한다.
2. 관리자 권한 및 OTP 인증을 설정한다.
3. 개인 관리자 로그인과 관리 권한을 검증한다.
4. 비상 관리자 계정 또는 복구 절차를 확보한다.
5. Deployment에서 Bootstrap Secret 참조를 제거한다.
6. 재배포 후 Keycloak 정상 동작을 확인한다.
7. 기존 Bootstrap 관리자 계정을 삭제한다.
8. 완료된 Bootstrap Job과 Bootstrap Secret을 삭제한다.

새로운 환경을 최초 구축할 때는 Bootstrap Secret 참조를
임시로 복원하고 초기화 절차를 수행해야 한다.

keycloak-bootstrap-job.yaml은 초기 구축용으로 유지하며,
일반 운영 배포 과정에서는 실행하지 않는다.

## Accounting 및 감사 로그 설정

### AIM Realm

- User Events 저장 활성화
- User Events 보존 기간: 30일
- Admin Events 저장 활성화
- Admin Events 보존 기간: 90일
- Include Representation: 비활성화
- 관리자 및 사용자 인증 관련 이벤트 기록

AIM Realm의 감사 설정은 aim-realm.template.json에서 관리한다.

### Master Realm

Master Realm의 감사 설정은 초기 구축 후 관리자 콘솔에서
별도로 활성화한다.

- User Events 저장 활성화
- Admin Events 저장 활성화
- User Events 보존 기간: 90일
- Admin Events 보존 기간: 365일
- Include Representation: 비활성화
- 로그인 및 비밀번호 변경 이벤트 기록
- UPDATE_TOTP 및 REMOVE_TOTP 이벤트 기록

최상위 관리자 계정에는 OTP 인증을 적용한다.

### 운영 설정 변경 시 주의사항

Keycloak 시작 시 Realm Import는 기존 Realm을 덮어쓰지 않는다.
따라서 운영 Realm 설정을 변경할 때는 관리 콘솔 또는
Admin REST API에서 적용하고, 신규 환경 재현을 위해
Realm Template에도 동일한 설정을 반영한다.

실제 사용자 정보, 인증 자격 증명 및 감사 로그는
Git 저장소에 저장하지 않는다.

## Accounting 및 감사 로그 조회

AIM 서비스의 사용자 인증 이력과 관리자 작업 이력을
조회하기 위해 별도의 감사 전용 Client를 사용한다.

### Audit Client

- Realm: aim
- Client ID: aim-audit
- 인증 방식: Client Credentials
- Client Scope: kc-admin-api
- 관리 권한: realm-management/view-events
- Full Scope Allowed: false
- 일반 회원 그룹 소속: 없음

### Kubernetes Secret

| Namespace | Secret | Key |
|---|---|---|
| security | keycloak-runtime | AIM_AUDIT_CLIENT_SECRET |
| cnc-wearpoint | keycloak-audit | KEYCLOAK_AUDIT_CLIENT_SECRET |

실제 Client Secret은 Git 저장소에 저장하지 않는다.

### 감사 로그 API

- GET /admin/realms/aim/events
- GET /admin/realms/aim/admin-events

감사 전용 서비스 계정은 로그 읽기만 수행하며,
사용자 관리, Client 관리 및 로그 삭제 권한을 부여하지 않는다.

서비스의 Accounting API는 인증된 AIM 관리자만 접근할 수 있도록
백엔드에서 별도로 권한을 검증해야 한다.

### 초기 구성 자동화

신규 Realm 생성 이후 Bootstrap 스크립트를 실행하면
감사 전용 서비스 계정의 Role 및 Role Scope를 설정하고
기본 pending-members 그룹에서 제거한다.

기존 운영 Realm에는 Realm Import를 강제로 다시 수행하지 않는다.

## 서비스 계정 및 회원 권한 관리

### 백엔드 서비스 계정 (aim-backend)

`bootstrap-service-accounts.py`를 통해 다음 권한을 부여하고 검증한다.

| 권한 | 용도 |
|---|---|
| aim-approval-service | 회원 승인 및 거절 정책 적용 |
| query-users | 사용자 검색 |
| query-groups | 그룹 검색 |
| view-users | 작업 기록의 사용자 정보 조회 및 메일 발송에 필요한 사용자 정보 조회 |

사용자 조회 권한과 관리 권한을 분리하며, manage-users 및 realm-admin과 같은 광범위한 관리 권한은 부여하지 않는다.

### 회원탈퇴 권한

- aim-user: account/delete-account 권한 상속
- approved-users: 일반 회원 역할 및 회원탈퇴 권한 부여
- approved-admins: 관리자 역할 부여
- pending-members: 승인 대기 역할 부여

### 운영 설정 변경 시 주의사항

- 신규 환경에서 Realm 템플릿과 Bootstrap 스크립트를 사용하여 초기 구성을 재현한다.
- 기존 Realm은 Keycloak 재시작 시 자동으로 덮어쓰지 않는다.
- 운영 콘솔에서 변경한 권한 및 정책은 Git 저장소에도 반영하여 설정 불일치를 방지한다.