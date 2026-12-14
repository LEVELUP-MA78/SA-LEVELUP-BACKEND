-- Cópia de REFERÊNCIA do script SQL MySQL do grupo (fonte de verdade: script do grupo/Aiven).
-- Apenas reformatado com quebras de linha; conteúdo igual ao recebido.
CREATE DATABASE IF NOT EXISTS industria_reservatorios;
USE industria_reservatorios;

-- ============================================================================
-- 1. MÓDULO DE ACESSO E COLABORADORES (RBAC INDUSTRIAL)
-- ============================================================================
CREATE TABLE perfis (
    id_perfil INT AUTO_INCREMENT PRIMARY KEY,
    nome_perfil VARCHAR(50) NOT NULL UNIQUE,
    descricao_perfil TEXT
);

CREATE TABLE usuarios (
    id_usuario INT AUTO_INCREMENT PRIMARY KEY,
    perfil_id INT NOT NULL,
    matricula VARCHAR(20) NOT NULL UNIQUE,
    nome_usuario VARCHAR(100) NOT NULL,
    cargo VARCHAR(60) NOT NULL,
    turno ENUM('1º Turno', '2º Turno', '3º Turno', 'Administrativo') DEFAULT 'Administrativo',
    email_usuario VARCHAR(100) NOT NULL UNIQUE,
    senha_hash VARCHAR(255) NOT NULL,
    ativo BOOLEAN DEFAULT TRUE,
    criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (perfil_id) REFERENCES perfis(id_perfil) ON DELETE RESTRICT ON UPDATE CASCADE
);

-- ============================================================================
-- 2. MÓDULO DE ATIVOS HIDRÁULICOS (RESERVATÓRIOS E INSTRUMENTAÇÃO)
-- ============================================================================
CREATE TABLE setores_planta (
    id_setor INT AUTO_INCREMENT PRIMARY KEY,
    nome_setor VARCHAR(100) NOT NULL UNIQUE,
    descricao_setor TEXT
);

CREATE TABLE reservatorios (
    id_reservatorio INT AUTO_INCREMENT PRIMARY KEY,
    setor_id INT NOT NULL,
    tag_ativo VARCHAR(20) NOT NULL UNIQUE,
    nome_reservatorio VARCHAR(100) NOT NULL,
    capacidade_maxima_litros DECIMAL(10, 2) NOT NULL DEFAULT 8500.00,
    nivel_alerta_minimo_pct INT NOT NULL DEFAULT 30,  -- Alerta de nível baixo em 30%
    nivel_alerta_maximo_pct INT NOT NULL DEFAULT 90,  -- Alerta de nível alto em 90%
    status_operacional ENUM('Operando', 'Em Manutenção', 'Crítico', 'Parado') DEFAULT 'Operando',
    ultima_atualizacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (setor_id) REFERENCES setores_planta(id_setor) ON DELETE RESTRICT ON UPDATE CASCADE
);

-- ============================================================================
-- 3. MÓDULO DE TELEMETRIA E VARIÁVEIS DE PROCESSO
-- ============================================================================
CREATE TABLE leituras_telemetria (
    id_leitura BIGINT AUTO_INCREMENT PRIMARY KEY,
    reservatorio_id INT NOT NULL,
    nivel_percentual INT NOT NULL,       -- Nível do reservatório (0 a 100%)
    corrente DECIMAL(6, 2) NOT NULL,     -- A - Operação nominal em 220V (Ex: 3.75)
    vibracao DECIMAL(6, 2) NOT NULL,     -- mm/s (Ex: 1.45)
    rotacao INT NOT NULL,                -- RPM (Ex: 3480)
    temperatura DECIMAL(5, 2) NOT NULL,  -- °C (Ex: 52.5)
    estado INT NOT NULL,                 -- 1: Crítico, 3: Encher, 5: 50%, 7: 70%, 9: Crítico
    pressao DECIMAL(6, 2) NOT NULL,      -- bar
    vazao DECIMAL(10, 2) NOT NULL,       -- L
    registrado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (reservatorio_id) REFERENCES reservatorios(id_reservatorio) ON DELETE CASCADE
);

-- ============================================================================
-- 4. MÓDULO DE ALARMES E EVENTOS DO SISTEMA
-- ============================================================================
CREATE TABLE alarmes_sistema (
    id_alarme BIGINT AUTO_INCREMENT PRIMARY KEY,
    reservatorio_id INT NOT NULL,
    leitura_id BIGINT DEFAULT NULL,
    classe_alarme ENUM('AVISO', 'ERRO', 'Info', 'AlarmesBomba') NOT NULL,
    mensagem_alarme VARCHAR(255) NOT NULL,
    nivel_registrado INT,
    estado_operacao INT,
    reconhecido BOOLEAN DEFAULT FALSE,
    criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (reservatorio_id) REFERENCES reservatorios(id_reservatorio) ON DELETE CASCADE,
    FOREIGN KEY (leitura_id) REFERENCES leituras_telemetria(id_leitura) ON DELETE SET NULL
);

-- ============================================================================
-- 5. MÓDULO DE MANUTENÇÃO (SOLICITAÇÕES E ORDENS DE SERVIÇO - O.S.)
-- ============================================================================
CREATE TABLE solicitacoes_servico (
    id_ss INT AUTO_INCREMENT PRIMARY KEY,
    reservatorio_id INT NOT NULL,
    solicitante_id INT NOT NULL,
    tecnico_responsavel_id INT DEFAULT NULL,
    aprovador_id INT DEFAULT NULL,
    descricao_problema TEXT NOT NULL,
    prioridade ENUM('Baixa', 'Média', 'Alta', 'Crítica') DEFAULT 'Média',
    tipo_manutencao ENUM('Corretiva', 'Preventiva', 'Preditiva') DEFAULT 'Corretiva',
    status ENUM('Aberta', 'Em Análise', 'Aguardando Peças', 'Em Execução', 'Aguardando Validação', 'Concluída') DEFAULT 'Aberta',
    criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    atualizado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (reservatorio_id) REFERENCES reservatorios(id_reservatorio) ON DELETE CASCADE,
    FOREIGN KEY (solicitante_id) REFERENCES usuarios(id_usuario) ON DELETE CASCADE,
    FOREIGN KEY (tecnico_responsavel_id) REFERENCES usuarios(id_usuario) ON DELETE SET NULL,
    FOREIGN KEY (aprovador_id) REFERENCES usuarios(id_usuario) ON DELETE SET NULL
);

CREATE TABLE ordens_servico (
    id_os INT AUTO_INCREMENT PRIMARY KEY,
    solicitacao_id INT NOT NULL,
    reservatorio_id INT NOT NULL,
    tecnico_executor_id INT NOT NULL,
    tipo_manutencao ENUM('Corretiva', 'Preventiva', 'Preditiva', 'Melhoria') NOT NULL,
    descricao_execucao TEXT NOT NULL,
    pecas_utilizadas TEXT,
    data_execucao DATE NOT NULL,
    hora_inicio TIME NOT NULL,
    hora_fim TIME NOT NULL,
    criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (solicitacao_id) REFERENCES solicitacoes_servico(id_ss) ON DELETE CASCADE,
    FOREIGN KEY (reservatorio_id) REFERENCES reservatorios(id_reservatorio) ON DELETE CASCADE,
    FOREIGN KEY (tecnico_executor_id) REFERENCES usuarios(id_usuario) ON DELETE RESTRICT
);

-- ============================================================================
-- 6. MÓDULO DE ALMOXARIFADO TÉCNICO E PLANO PREVENTIVO (PMP)
-- ============================================================================
CREATE TABLE almoxarifado_pecas (
    id_peca INT AUTO_INCREMENT PRIMARY KEY,
    codigo_sku VARCHAR(30) NOT NULL UNIQUE,
    nome_peca VARCHAR(100) NOT NULL,
    especificacao_tecnica VARCHAR(150),
    quantidade_atual INT NOT NULL DEFAULT 0,
    estoque_minimo INT NOT NULL DEFAULT 2,
    localizacao_estoque VARCHAR(50)
);

CREATE TABLE plano_manutencao_preventiva (
    id_pmp INT AUTO_INCREMENT PRIMARY KEY,
    reservatorio_id INT NOT NULL,
    tecnico_responsavel_id INT DEFAULT NULL,
    codigo_pmp VARCHAR(50) NOT NULL UNIQUE,
    titulo_atividade VARCHAR(100) NOT NULL,
    descricao_atividade TEXT,
    frequencia ENUM('Semanal', 'Quinzenal', 'Mensal', 'Semestral', 'Anual') NOT NULL,
    data_proxima_execucao DATE NOT NULL,
    status ENUM('Agendada', 'Em Execução', 'Concluída', 'Atrasada') DEFAULT 'Agendada',
    FOREIGN KEY (reservatorio_id) REFERENCES reservatorios(id_reservatorio) ON DELETE CASCADE,
    FOREIGN KEY (tecnico_responsavel_id) REFERENCES usuarios(id_usuario) ON DELETE SET NULL
);

-- ============================================================================
-- 7. TRIGGER DE ALERTAS AUTOMÁTICOS (30% E 90%)
-- ============================================================================
DELIMITER //

CREATE TRIGGER trg_alerta_nivel_reservatorio
AFTER INSERT ON leituras_telemetria
FOR EACH ROW
BEGIN
    -- Alerta quando atingir 30% ou menos (Nível Baixo)
    IF NEW.nivel_percentual <= 30 THEN
        INSERT INTO alarmes_sistema (reservatorio_id, leitura_id, classe_alarme, mensagem_alarme, nivel_registrado, estado_operacao)
        VALUES (
            NEW.reservatorio_id,
            NEW.id_leitura,
            IF(NEW.estado = 1, 'ERRO', 'AVISO'),
            CONCAT('ALERTA DE NÍVEL BAIXO: Reservatório atingiu ', NEW.nivel_percentual, '% (Limite mínimo: 30%).'),
            NEW.nivel_percentual,
            NEW.estado
        );
    END IF;

    -- Alerta quando atingir 90% ou mais (Nível Alto)
    IF NEW.nivel_percentual >= 90 THEN
        INSERT INTO alarmes_sistema (reservatorio_id, leitura_id, classe_alarme, mensagem_alarme, nivel_registrado, estado_operacao)
        VALUES (
            NEW.reservatorio_id,
            NEW.id_leitura,
            IF(NEW.estado = 9, 'ERRO', 'AVISO'),
            CONCAT('ALERTA DE NÍVEL ALTO: Reservatório atingiu ', NEW.nivel_percentual, '% (Limite máximo: 90%).'),
            NEW.nivel_percentual,
            NEW.estado
        );
    END IF;
END //

DELIMITER ;
