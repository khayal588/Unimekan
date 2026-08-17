#!/data/data/com.termux/files/usr/bin/bash
cd ~/unimekan

# .env varsa yüklə
if [ -f .env ]; then
  export $(cat .env | xargs)
fi

# venv varsa aktivləşdir
if [ -d venv ]; then
  source venv/bin/activate
fi

echo "🚀 UniMəkan başladılır... http://localhost:5000"
echo "Dayandırmaq üçün CTRL+C"

while true
do
    python app.py
    EXIT_CODE=$?
    echo "⚠️ Server dayandı (kod: $EXIT_CODE). 2 saniyəyə restart..."
    sleep 2
done
