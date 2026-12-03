// Проверочная схема ядра (не пример для пользователя). Ожидаемое поведение:
// схема без такта, led повторяет инверсию кнопки S1. Блок initial вызывает $finish
// при первом вычислении модели: ядро завершает модель при запуске (замечание MODEL_FINISH).
module top (
    input  wire btn1,
    output wire led
);
    assign led = ~btn1;

    initial $finish;
endmodule
