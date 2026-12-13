MODULE := organism
BINARY := bin/organism
IMAGE  := organism:latest

.PHONY: all tidy test race bench-zero-gc bench run simple drone build docker deploy down logs ps monitoring-up monitoring-down clean mesh probe organism-tests organism-tests-timings

all: tidy test race bench-zero-gc build

tidy:
	go mod tidy

test:
	go test -v ./...

race:
	go test -v -race ./...

bench-zero-gc:
	go test -v -run=TestZero ./modules/bus/... ./modules/front/...

bench:
	go test -bench=. -benchmem ./modules/bus/... ./modules/front/...

run:
	go run ./cmd/organism/...

# Живая память: нервная система организма на :8003 (книжная память, диалог)
mesh:
	cd matryoshka4 && python3 organism/neural_mesh.py

# Пробирник: пробы стыковок кусков (словари↔книга↔Cozo↔ответ↔рост)
probe:
	cd matryoshka4 && python3 -m organism.probe_harness

# Связка тестов организма: канонический полный набор (контракт дома,
# сейчас Ran 650 — счёт растёт вместе с новыми тестами).
# Запускать ТОЛЬКО из matryoshka4 — модули импортируются как organism.*,
# из корня репозитория часть тестов не загружается.
organism-tests:
	cd matryoshka4 && python3 -m unittest discover -s organism -p 'test_*.py'

# Тайминговые тесты отдельно: пороги (30/50/300/500 мс) «на грани» и на
# нагруженной машине падают честно, но не по вине кода. Это инструмент
# перезапуска на голодной машине, а не замена полной связке.
organism-tests-timings:
	cd matryoshka4 && python3 -m unittest -v \
		organism.test_autonomous_pulse \
		organism.test_nano_allies \
		organism.test_polyphonic_biocenosis \
		organism.test_qualitative_leap \
		organism.test_style_synth \
		organism.test_reservoir_prc

simple:
	go run ./examples/simple/main.go

drone:
	go run ./examples/drone/main.go

build:
	mkdir -p bin
	CGO_ENABLED=0 go build -ldflags="-s -w" -o $(BINARY) ./cmd/organism/...

docker:
	docker build -t $(IMAGE) .

deploy:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f

ps:
	docker compose ps

monitoring-up:
	docker compose -f deploy/docker-compose.monitoring.yml up -d

monitoring-down:
	docker compose -f deploy/docker-compose.monitoring.yml down

pv:
	kubectl apply -f deploy/k8s/pv.yaml

clean:
	rm -rf bin
