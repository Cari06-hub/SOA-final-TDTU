@echo off
chcp 65001 >nul
echo Dang khoi dong cac Microservices ^& API Gateway...

start "Auth Service (8001)" cmd /k "php -S localhost:8001 -t services/auth_service"
start "Fee Service (8002)" cmd /k "php -S localhost:8002 -t services/fee_service"
start "OTP Service (8003)" cmd /k "cd services/otp_service && python otp.py"
javac -encoding UTF-8 -cp ".;services/payment_service/postgresql-42.7.3.jar" services/payment_service/*.java
start "Payment Service (8004)" cmd /k "java -cp .;services/payment_service/postgresql-42.7.3.jar services.payment_service.payment_process"

timeout /t 2 >nul
start "API Gateway (8000)" cmd /k "python gateway.py"

timeout /t 1 >nul
start http://localhost:8000/docs.html
