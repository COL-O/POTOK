#!/usr/bin/env bash
# usb_sync.sh — Офлайн синхронизация двух цехов через USB-флешку

source "$(dirname "${BASH_SOURCE[0]}")/env.sh"

ACTION=${1:-export}
USB_PATH=${2:-/media/usb}

case "$ACTION" in
    export)
        echo "Экспорт op-log из tb-core на флешку..."
        mkdir -p "$USB_PATH"
        OUT_FILE="$USB_PATH/tb_sync_$(date +%Y%m%d_%H%M%S).zip"
        curl -s -X POST "http://127.0.0.1:$TB_CORE_PORT/api/v1/usb/export" -o "$OUT_FILE"
        if [ -s "$OUT_FILE" ]; then
            echo "Успешно экспортировано: $OUT_FILE ($(du -h "$OUT_FILE" | cut -f1))"
            sha256sum "$OUT_FILE"
        else
            echo "Ошибка: экспорт не удался."
            exit 1
        fi
        ;;

    import)
        ZIP_FILE=$(ls -t "$USB_PATH"/tb_sync_*.zip 2>/dev/null | head -n1)
        if [ -z "$ZIP_FILE" ]; then
            echo "Ошибка: архив tb_sync_*.zip не найден в $USB_PATH"
            exit 1
        fi
        echo "Импорт op-log из $ZIP_FILE..."
        RES=$(curl -s -X POST --data-binary @"$ZIP_FILE" "http://127.0.0.1:$TB_CORE_PORT/api/v1/usb/import")
        echo "Ответ tb-core: $RES"
        ;;

    *)
        echo "Использование: $0 [export|import] [/путь/к/флешке]"
        exit 1
        ;;
esac
