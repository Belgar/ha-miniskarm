ARG BUILD_FROM
FROM $BUILD_FROM

RUN apk add --no-cache python3 py3-pip py3-pillow py3-pyserial py3-numpy font-dejavu git \
    && git clone --depth 1 https://github.com/mathoudebine/turing-smart-screen-python.git /opt/turing-smart-screen-python \
    && apk del git

COPY miniskarm.py /opt/miniskarm.py
COPY run.sh /run.sh
RUN chmod a+x /run.sh

CMD ["/run.sh"]
