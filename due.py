#!/usr/bin/env python3
"""예약 실행이 지금 갱신할 차례인지 알려 준다. 차례면 true, 아니면 false 를 적는다.

하루에 두 번 갱신한다. 그날 처음 온 예약 실행이 한 번, 낮 12시 뒤에 온 예약 실행이 한 번 더 한다.
아침에 올라온 보도자료와 인스타그램 글을 그날 안에 담으려는 것이다.
"""
import datetime as dt

from collect import KST, load

NOON = 12  # 이 시각부터 온 예약 실행은 그날 두 번째 갱신을 할 수 있다
GAP = dt.timedelta(hours=3)  # 앞 갱신이 늦게 끝난 날에 바로 이어서 또 돌지 않게 한다


def due(status, now):
    done = []
    for s in status.values():
        try:
            done.append(dt.datetime.fromisoformat(s["checked"]).astimezone(KST))
        except (KeyError, TypeError, ValueError):
            pass
    today = [t for t in done if t.date() == now.date()]
    if not today:
        return True
    return now.hour >= NOON and max(today).hour < NOON and now - max(today) >= GAP


if __name__ == "__main__":
    print(str(due(load("status.json", {}), dt.datetime.now(KST))).lower())
