#!/bin/bash
# Reclassifica o G29 como joystick (evita ser detectado como mouse)

EVENT=$(readlink -f /dev/input/by-id/usb-Logitech_G29_Driving_Force_Racing_Wheel-event-joystick 2>/dev/null | grep -o 'event[0-9]*')

if [ -z "$EVENT" ]; then
    echo "G29 não encontrado. Conecta o volante e tenta de novo."
    exit 1
fi

echo "G29 detectado em /dev/input/$EVENT"
sudo systemd-hwdb update
sudo udevadm trigger /dev/input/$EVENT
echo "Pronto. Volante reclassificado como joystick."
