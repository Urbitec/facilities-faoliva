/**
 * =====================================================================
 *  Chamados Facilities | F A Oliva — E-mails do SISTEMA (FastAPI)
 *  Mesmo padrão visual do script do AppSheet: logo inline, faixa #D1003F,
 *  container 720px Arial e rodapé "Mensagem automática".
 * =====================================================================
 *
 *  Publicado como WEB APP. O sistema manda um POST em JSON com todos os
 *  dados do chamado; este script só monta o e-mail e envia pelo Gmail.
 *  Não lê planilha nenhuma.
 *
 *  Configuração (uma vez):
 *   1. Configurações do projeto > Propriedades do script > adicionar
 *        CHAMADOS_TOKEN = (o mesmo valor de EMAIL_WEBAPP_TOKEN no .env)
 *   2. Implantar > Nova implantação > Tipo: App da Web
 *        Executar como: Eu (backup.google@faoliva.com.br)
 *        Quem pode acessar: Qualquer pessoa
 *   3. Copiar a URL (termina em /exec) para EMAIL_WEBAPP_URL no .env
 *
 *  Depois de alterar o código: Implantar > Gerenciar implantações >
 *  editar (lápis) > Versão: Nova versão. A URL continua a mesma.
 */

const CONFIG_EMAIL = {
  remetente:   'Chamados Facilities | F A Oliva',
  replyTo:     '',          // opcional (ex.: 'informatica@faoliva.com.br')
  corDestaque: '#D1003F',
  logoDrive:   'https://drive.google.com/file/d/1kUNmbtaWvld1dPr5T9PqoZFtiXpK52lg/view?usp=sharing',
  logoAltura:  44,
};

/* ============================ Web app ============================ */

function doPost(e) {
  try {
    const dados = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    const token = PropertiesService.getScriptProperties().getProperty('CHAMADOS_TOKEN');
    if (!token || dados.token !== token) return json_({ ok: false, erro: 'Token inválido' });
    enviarEmail_(dados);
    return json_({ ok: true });
  } catch (err) {
    console.error(err);
    return json_({ ok: false, erro: String(err && err.message || err) });
  }
}

/** Abrir a URL /exec no navegador mostra isto: serve para conferir se está publicado. */
function doGet() {
  return json_({ ok: true, servico: 'Chamados Facilities - e-mails', cota: MailApp.getRemainingDailyQuota() });
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

/* ============================ Envio ============================ */

function enviarEmail_(d) {
  const tipo = String(d.tipo || '').toUpperCase();
  const para = normalizarEmails_(d.para);
  if (!para.length) throw new Error('Sem destinatário (tipo=' + tipo + ')');
  const cc = normalizarEmails_(d.cc).filter(function (e) { return para.indexOf(e) === -1; });

  const ch = d.chamado || {};
  const foto = getFotoBlob_(d.foto);
  const email = montarEmail_(tipo, ch, d.linkChamado || '', d.linkAvaliar || '', !!foto);
  const logo = getLogoBlob_();

  const opcoes = {
    to: para.join(','),
    subject: email.assunto,
    htmlBody: wrapper_(email.conteudo, !!logo),
    body: htmlParaTexto_(email.conteudo),
    name: CONFIG_EMAIL.remetente,
  };
  if (cc.length) opcoes.cc = cc.join(',');
  const imagens = {};
  if (logo) imagens.logoFaOliva = logo;
  if (foto) imagens.fotoChamado = foto;
  if (Object.keys(imagens).length) opcoes.inlineImages = imagens;
  if (CONFIG_EMAIL.replyTo) opcoes.replyTo = CONFIG_EMAIL.replyTo;

  MailApp.sendEmail(opcoes);
  console.log(tipo + ' | ' + ch.protocolo + ' → ' + opcoes.to + (opcoes.cc ? ' | cc: ' + opcoes.cc : ''));
}

/* ============================ Conteúdo ============================ */

function montarEmail_(tipo, ch, linkChamado, linkAvaliar, temFoto) {
  const categoriaTxt = ch.subcategoria ? ch.categoria + ' › ' + ch.subcategoria : ch.categoria;
  const dados = [
    ['Protocolo',   ch.protocolo],
    ['Aberto em',   ch.abertura],
    ['Solicitante', ch.solicitanteSetor ? ch.solicitanteNome + ' (' + ch.solicitanteSetor + ')' : ch.solicitanteNome],
    ['Categoria',   categoriaTxt],
    ['Quantidade',  ch.quantidade],
    ['Local',       ch.local],
    ['Descrição',   ch.descricao],
  ];
  const tabela = tabelaDados_(dados) + (temFoto ? fotoBloco_() : '');

  switch (tipo) {
    case 'ABERTO':
      return {
        assunto: 'Chamado ' + ch.protocolo + ' registrado',
        conteudo:
          titulo_('Chamado registrado') +
          paragrafo_('Olá, <b>' + esc_(ch.solicitanteNome) + '</b>.') +
          paragrafo_('Recebemos o seu chamado. Status atual: <b>' + esc_(ch.status) + '</b>. ' +
                     'Você será avisado por e-mail quando ele for concluído.') +
          tabela +
          botoes_([['Acompanhar chamado', linkChamado]]),
      };

    case 'RESPONSAVEL': {
      const status = String(ch.status || '');
      const manutencao = status === 'Aguardando Manutenção';
      const aprovacao = !manutencao && status.indexOf('Aguardando') === 0;
      let titulo, intro, botao, prefixo;
      if (manutencao) {
        prefixo = '[Manutenção] ';
        titulo = 'Chamado aguardando a Manutenção';
        intro = 'O chamado abaixo foi aprovado. Aceite se a sua equipe vai executar, ou recuse para o SST contratar um terceiro.';
        botao = 'Aceitar / Recusar';
      } else if (aprovacao) {
        prefixo = '[Aprovação] ';
        titulo = 'Chamado aguardando sua aprovação';
        intro = 'O chamado abaixo está na etapa <b>' + esc_(status) + '</b> e precisa da sua aprovação ou reprovação.';
        botao = 'Aprovar / Reprovar';
      } else if (ch.terceiro) {
        prefixo = '[Terceiro] ';
        titulo = 'Chamado recusado pela Manutenção';
        intro = 'A equipe de Manutenção não vai executar este chamado. Ele fica com o SST para contratação de terceiro. ' +
                'Conclua o chamado no sistema quando o serviço for feito.';
        botao = 'Abrir chamado';
      } else {
        prefixo = '[Execução] ';
        titulo = 'Chamado liberado para execução';
        intro = 'O chamado abaixo foi aprovado e está liberado para a sua equipe executar.';
        botao = 'Abrir chamado';
      }
      return {
        assunto: prefixo + 'Chamado ' + ch.protocolo + ' – ' + ch.categoria,
        conteudo: titulo_(titulo) + paragrafo_(intro) + tabela + botoes_([[botao, linkChamado]]),
      };
    }

    case 'CONCLUIDO':
      return {
        assunto: 'Chamado ' + ch.protocolo + ' concluído',
        conteudo:
          titulo_('Chamado concluído') +
          paragrafo_('Olá, <b>' + esc_(ch.solicitanteNome) + '</b>.') +
          paragrafo_('O seu chamado foi concluído' +
                     (ch.concluidoPor ? ' por <b>' + esc_(ch.concluidoPor) + '</b>' : '') +
                     (ch.fechamento ? ' em ' + esc_(ch.fechamento) : '') + '.') +
          (ch.obsExecucao ? destaque_('Observação da execução', ch.obsExecucao, '#E8F5E9', '#2E7D32') : '') +
          tabela +
          paragrafo_('Se quiser, avalie o atendimento. É opcional e leva menos de um minuto.') +
          botoes_([['Avaliar atendimento', linkAvaliar], ['Ver chamado', linkChamado]]),
      };

    case 'CANCELADO':
      if (ch.canceladoPeloSolicitante) {
        return {
          assunto: 'Chamado ' + ch.protocolo + ' cancelado',
          conteudo:
            titulo_('Chamado cancelado') +
            paragrafo_('O chamado abaixo foi cancelado pelo solicitante, <b>' + esc_(ch.solicitanteNome) +
                       '</b>. Não é necessária nenhuma ação.') +
            destaque_('Motivo', ch.motivo || 'Cancelado pelo solicitante', '#FDECEF', CONFIG_EMAIL.corDestaque) +
            tabela +
            botoes_([['Ver chamado', linkChamado]]),
        };
      }
      return {
        assunto: 'Chamado ' + ch.protocolo + ' reprovado',
        conteudo:
          titulo_('Chamado reprovado') +
          paragrafo_('Olá, <b>' + esc_(ch.solicitanteNome) + '</b>.') +
          paragrafo_('O seu chamado foi reprovado' +
                     (ch.canceladoPor ? ' por <b>' + esc_(ch.canceladoPor) + '</b>' : '') +
                     '. Se necessário, abra um novo chamado com os ajustes indicados.') +
          destaque_('Motivo', ch.motivo || '(não informado)', '#FDECEF', CONFIG_EMAIL.corDestaque) +
          tabela +
          botoes_([['Ver chamado', linkChamado]]),
      };

    default:
      throw new Error('Tipo de e-mail desconhecido: "' + tipo + '"');
  }
}

/* ============================ Moldura padrão F A Oliva ============================ */

function wrapper_(conteudoInterno, temLogo) {
  const cabecalho = temLogo
    ? '<img src="cid:logoFaOliva" alt="F A Oliva" style="height:' + CONFIG_EMAIL.logoAltura + 'px;display:block;">'
    : '<span style="font-size:20px;font-weight:bold;color:' + CONFIG_EMAIL.corDestaque + ';">F A Oliva</span>';

  return ''
    + '<div style="max-width:720px;margin:0 auto;font-family:Arial,Helvetica,sans-serif;color:#333333;font-size:14px;line-height:1.6;">'
    +   '<div style="padding:16px 0;border-bottom:3px solid ' + CONFIG_EMAIL.corDestaque + ';">' + cabecalho + '</div>'
    +   '<div style="padding:24px 0;">' + conteudoInterno + '</div>'
    +   '<div style="padding-top:12px;border-top:1px solid #e0e0e0;font-size:11px;color:#999999;">'
    +     'Mensagem automática — ' + esc_(CONFIG_EMAIL.remetente) + '. Não é necessário responder.'
    +   '</div>'
    + '</div>';
}

function titulo_(txt) {
  return '<h2 style="margin:0 0 16px;font-size:18px;color:#222222;">' + esc_(txt) + '</h2>';
}

/** Recebe HTML já tratado (pode conter <b>); dados externos devem vir com esc_(). */
function paragrafo_(html) {
  return '<p style="margin:0 0 12px;">' + html + '</p>';
}

function tabelaDados_(linhas) {
  const corpo = linhas
    .filter(function (l) { return l[1] !== '' && l[1] !== null && l[1] !== undefined; })
    .map(function (l, i) {
      const fundo = i % 2 ? '#ffffff' : '#fafafa';
      return '<tr style="background:' + fundo + ';">'
        + '<td style="padding:8px 12px;border:1px solid #e0e0e0;width:140px;color:#666666;vertical-align:top;">' + esc_(l[0]) + '</td>'
        + '<td style="padding:8px 12px;border:1px solid #e0e0e0;">' + esc_(l[1]).replace(/\n/g, '<br>') + '</td>'
        + '</tr>';
    }).join('');

  return ''
    + '<table style="width:100%;border-collapse:collapse;margin:16px 0 20px;font-size:13px;">'
    +   '<tr><th colspan="2" style="background:' + CONFIG_EMAIL.corDestaque + ';color:#ffffff;text-align:left;padding:8px 12px;">Dados do chamado</th></tr>'
    +   corpo
    + '</table>';
}

function fotoBloco_() {
  return ''
    + '<div style="margin:0 0 20px;">'
    +   '<div style="font-size:12px;color:#666666;margin-bottom:6px;">Foto anexada ao chamado</div>'
    +   '<img src="cid:fotoChamado" alt="Foto do chamado" '
    +     'style="display:block;width:380px;max-width:100%;height:auto;border:1px solid #e0e0e0;border-radius:6px;">'
    + '</div>';
}

function destaque_(rotulo, texto, fundo, cor) {
  return ''
    + '<div style="background:' + fundo + ';border-left:4px solid ' + cor + ';padding:10px 14px;margin:16px 0;">'
    +   '<div style="font-weight:bold;color:' + cor + ';margin-bottom:4px;">' + esc_(rotulo) + '</div>'
    +   '<div>' + esc_(texto).replace(/\n/g, '<br>') + '</div>'
    + '</div>';
}

function botoes_(lista) {
  return (lista || [])
    .filter(function (b) { return b[1]; })
    .map(function (b, i) {
      const estilo = i === 0
        ? 'background:' + CONFIG_EMAIL.corDestaque + ';color:#ffffff;border:1px solid ' + CONFIG_EMAIL.corDestaque + ';'
        : 'background:#ffffff;color:' + CONFIG_EMAIL.corDestaque + ';border:1px solid ' + CONFIG_EMAIL.corDestaque + ';';
      return '<a href="' + esc_(b[1]) + '" target="_blank" style="display:inline-block;margin:0 8px 8px 0;padding:10px 20px;'
        + 'border-radius:4px;text-decoration:none;font-weight:bold;' + estilo + '">' + esc_(b[0]) + '</a>';
    }).join('');
}

/* ============================ Logo ============================ */

let _logoCache; // undefined = não tentou; null = falhou; Blob = ok

function getLogoBlob_() {
  if (_logoCache !== undefined) return _logoCache;
  _logoCache = null;
  try {
    const id = extrairIdDrive_(CONFIG_EMAIL.logoDrive);
    if (!id) return null;
    const resp = UrlFetchApp.fetch('https://drive.google.com/uc?export=download&id=' + id,
                                   { muteHttpExceptions: true, followRedirects: true });
    if (resp.getResponseCode() !== 200) return null;
    const blob = resp.getBlob();
    const tipo = blob.getContentType() || '';
    if (tipo.indexOf('image/') !== 0) return null;
    const ext = tipo === 'image/png' ? '.png' : tipo === 'image/jpeg' ? '.jpg' : tipo === 'image/gif' ? '.gif' : '.img';
    _logoCache = blob.setName('logoFaOliva' + ext);   // sem extensão o Gmail não renderiza o cid
  } catch (err) {
    console.warn('Falha ao carregar logo: ' + err);
  }
  return _logoCache;
}

/** Foto enviada pelo sistema em base64 ({nome, mime, b64}). null se não veio ou se for inválida. */
function getFotoBlob_(foto) {
  if (!foto || !foto.b64) return null;
  try {
    const mime = String(foto.mime || 'image/jpeg');
    if (mime.indexOf('image/') !== 0) return null;
    return Utilities.newBlob(Utilities.base64Decode(foto.b64), mime, foto.nome || 'fotoChamado.jpg');
  } catch (err) {
    console.warn('Foto inválida no payload: ' + err);
    return null;   // o e-mail sai sem foto, mas sai
  }
}

function extrairIdDrive_(valor) {
  const s = String(valor || '').trim();
  if (!s) return '';
  const m = s.match(/\/d\/([a-zA-Z0-9_-]+)/) || s.match(/[?&]id=([a-zA-Z0-9_-]+)/);
  return m ? m[1] : s;
}

/* ============================ Utilitários ============================ */

function normalizarEmails_(entrada) {
  const lista = Array.isArray(entrada) ? entrada : String(entrada || '').split(/[,;]/);
  const re = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  const validos = [];
  lista.forEach(function (e) {
    const email = String(e || '').trim().toLowerCase();
    if (email && re.test(email) && validos.indexOf(email) === -1) validos.push(email);
  });
  return validos;
}

function htmlParaTexto_(html) {
  return String(html)
    .replace(/<a [^>]*href="(https?:[^"]+)"[^>]*>([^<]+)<\/a>/gi, '$2: $1\n')
    .replace(/<br\s*\/?>/gi, '\n')
    .replace(/<\/(p|div|tr|h[1-6]|li)>/gi, '\n')
    .replace(/<\/t[dh]>/gi, '  ')
    .replace(/<[^>]+>/g, '')
    .replace(/&nbsp;/g, ' ')
    .replace(/&lt;/g, '<').replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, '&')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}

function esc_(s) {
  return String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

/* ============================ Teste (rodar pelo editor) ============================ */

/** Manda os 4 modelos para você mesmo, com dados de exemplo. */
function testeEnvio() {
  const eu = Session.getActiveUser().getEmail();
  const ch = {
    id: 'teste', protocolo: 'CH-TESTE', abertura: '11/11/2026 08:00', solicitanteNome: 'Fulano', solicitanteSetor: 'TI',
    categoria: 'Manutenção predial', subcategoria: 'Manutenção Edificações', local: 'Corredor', descricao: 'Piso solto',
    quantidade: '2', status: 'Aguardando Gestor', terceiro: false, obsExecucao: 'Feito', concluidoPor: 'Geriel',
    canceladoPor: 'Gestor', motivo: 'Teste', fechamento: '11/11/2026 10:00',
  };
  ['ABERTO', 'RESPONSAVEL', 'CONCLUIDO', 'CANCELADO'].forEach(function (t) {
    enviarEmail_({ tipo: t, para: [eu], cc: [], chamado: ch,
                   linkChamado: 'https://facilities.faoliva.com.br/#/chamado/teste',
                   linkAvaliar: 'https://facilities.faoliva.com.br/#/chamado/teste/avaliar' });
  });
  const cancelado = Object.assign({}, ch, { canceladoPeloSolicitante: true, canceladoPor: ch.solicitanteNome,
                                             motivo: 'Cancelado pelo solicitante: abri errado' });
  enviarEmail_({ tipo: 'CANCELADO', para: [eu], cc: [], chamado: cancelado,
                 linkChamado: 'https://facilities.faoliva.com.br/#/chamado/teste' });
}
