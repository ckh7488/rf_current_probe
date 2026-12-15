# RF 전류 프로브와 Ethernet VNA 지그

산업용 Ethernet·24 V 하네스에서 간헐 오류가 날 때 케이블의 고주파 전류도 함께 변하는지 관측하는 프로젝트입니다. 분할 페라이트 코어로 연결된 케이블을 감싸고, 권선의 SMA 출력 전압을 50 Ω 계측기로 읽습니다. 평판 교정 지그는 코어를 지나는 기준 전류를 만들어 주파수별 전압-전류 환산에 씁니다.

Ethernet VNA 지그는 별도 보드입니다. B-RJ2 공통 발룬 보드는 RJ45 쌍을 SMA 50 Ω 포트에 연결하고, LLC·TE·Molex 어댑터는 각 커넥터에 맞게 배선을 이어 줍니다.

![A19 중앙 베이스, A18 앞뒤 베이스와 C10 클램프가 포함된 RF 전류 프로브 조립 CAD](docs/assets/rf-current-probe-a19.png)

*A19 조립 FreeCAD 원본을 렌더링했습니다. 가운데에 프로브 헤드와 평판 교정 PCB가 있고, 양쪽에 케이블 클램프가 있습니다.*

## 2026-12-15 기준 진행 상황

| 작업 | 확인한 범위 | 다음 확인 |
| --- | --- | --- |
| 설계·입고 | Head A04 SMA R2, Fixture A03 SMA R2, B-RJ2 PCB 4종과 A19/A18/C10 출력 15종 20개를 10월 21일 입고 기준과 대조했습니다. | [제작 원본·설치 수량·해시](docs/CURRENT_BUILD.md) |
| 실물 조립 | 10월 28일 납땜부 재확인 값은 2.1 Ω으로 보고됐습니다. 움직임에 따른 안정성은 미확인이며 클램프는 사용 보류입니다. | [도통과 클램프](docs/CURRENT_READINESS.md#실물-조립과-도통) |
| RF 프로브·지그 | 헤드 단독 입력 임피던스 봉우리는 24.13 MHz에서 재현됐습니다. 전달의 75–79 MHz 굴곡은 접지선·동축 배치와 수신 경로에 따라 달라졌습니다. | [실측·해석 대조](measurements/bench-2026/README.md) · [출력 기준 교정](analysis/OUTPUT_REFERENCE.md) |
| 하네스 관찰 | 센서 전원·회전별 RF 전압과 수신 기록을 비교했습니다. 10월 30일 한 프레임에서 패킷 5개가 빠졌고 지속 단절의 원인은 미확정입니다. | [관찰 일지와 기록 공백](measurements/bench-2026/observation/README.md) |
| Ethernet VNA | 10월 22일 두 지그와 랜선의 13개 스윕이 있습니다. 11월 17일 B-RJ2 한 장의 사전 예측 4개를 저장했고 해당 결선의 실측은 남아 있습니다. | [두 장 실측](measurements/bench-2026/ethernet/README.md) · [한 장 예측](selected-evidence/ethernet-vna-prediction-v1/README.md) · [다음 결선](measurements/ethernet-vna/README.md) |

**[실험 인계](measurements/bench-2026/README.md)**에 10월 22일~11월 6일의 [Touchstone 96개](measurements/bench-2026/sweeps.csv)와 [스코프 원본 파형 29개](measurements/bench-2026/scope/waveforms.csv)를 모았습니다. 현재 확인한 범위는 조건별 상대 응답과 표시 전압입니다. 절대 전달 임피던스와 전류 환산에는 실제 수신 경로의 교정과 불확도 검토가 남아 있습니다.

## 처음 보는 에이전트의 진입 순서

1. [AGENTS.md](AGENTS.md)와 [현재 진행 상태](docs/CURRENT_READINESS.md)에서 프로젝트 범위, 완료 조건, 남은 실물 확인을 읽습니다.
2. [제작 기준](docs/CURRENT_BUILD.md)에서 PCB·3D 출력 원본을 선택합니다. [문서 색인](docs/DOCUMENT_INDEX.md)에는 백서, 설계 결정, 벤치 절차와 날짜별 기록이 있습니다.
3. [실험 상태와 대표 파일](measurements/bench-2026/handoff.json)에서 이미 수행한 측정과 미확인 조건을 구별합니다. [RF 프로브 분석](analysis/README.md)과 [Ethernet VNA 비교](measurements/ethernet-vna/README.md)는 새 개체·결선별 세션으로 이어갑니다.

## Git만으로 확인할 수 있는 것

Linux 또는 Git Bash에서 `sha256sum -c release/design.sha256`을 실행하면 제작 기준의 공개 설계 파일 84개를 대조할 수 있습니다. Python 3.12에서 실험 자료의 해시·수치, 오프라인 분석 시험과 B-RJ2 파형 재계산을 확인할 수 있습니다. 저장소 루트에서 실행합니다.

```sh
python -m pip install -r analysis/requirements.txt
python -B measurements/bench-2026/verify.py
python -B -m pytest tests measurements/ethernet-vna -q -p no:cacheprovider
python -B selected-evidence/ethernet-vna-prediction-v1/verify.py --numerical
```

구조와 결선의 배경은 [RF 프로브 ATLAS](https://ckh7488.github.io/showcase/reports/rf-current-probe/)와 [Ethernet VNA ATLAS](https://ckh7488.github.io/showcase/reports/ethernet-vna-fixture/)에서 볼 수 있습니다. 리비전과 작업 상태는 위 제작 기준과 진행 상태를 사용합니다. 11월 4일 원본 보관 이력은 [최초 목록](SYNC_CHECKPOINT_20261104.json)과 [추가 목록](SYNC_SUPPLEMENT_20261104.json)에 남아 있습니다.
